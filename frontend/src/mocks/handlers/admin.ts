import { http, HttpResponse } from 'msw'
import type { ClinicAccountCreate, ClinicCreate, ClinicUpdate } from '../../api/schema'
import { authorizeAdmin } from '../access'
import { emailError } from '../auth-validation'
import {
  clinicAddressError,
  clinicNameError,
  closesError,
  locationErrors,
  phoneError,
  timeError,
  workDaysError,
} from '../clinic-validation'
import { conflict, fieldErrorList, notFound, readBody, unprocessable, validateBody } from '../http-utils'
import { notifyAppointment } from '../notify'
import {
  cancelFutureAppointments,
  clearFailures,
  findAccount,
  newAccount,
  newClinic,
  newTemporaryPassword,
  readServer,
  revokeUserTokens,
  toAdminClinic,
  toUser,
  updateServer,
  type MockClinic,
  type MockServerState,
} from '../server-state'

const clinicNotFound = () => notFound('Клиника не найдена')

function findClinic(state: MockServerState, rawId: unknown): MockClinic | undefined {
  const id = Number(rawId)
  return state.clinics.find((clinic) => clinic.id === id)
}

const accountOf = (state: MockServerState, clinic: MockClinic) =>
  state.accounts.find((item) => item.clinic_id === clinic.id)

const sortedDays = (days: number[]) => [...days].sort((a, b) => a - b)

// Как у бэкенда: сначала доступ, потом тело (422), потом поиск клиники (404).
export const adminHandlers = [
  http.get('*/api/admin/clinics', ({ request }) => {
    const state = readServer()
    const account = authorizeAdmin(state, request)
    if (account instanceof Response) return account
    return HttpResponse.json(state.clinics.map((clinic) => toAdminClinic(state, clinic)))
  }),

  http.post('*/api/admin/clinics', async ({ request }) => {
    const raw = await readBody(request)
    return updateServer((state) => {
      const account = authorizeAdmin(state, request)
      if (account instanceof Response) return account
      const opens = timeError(raw.opens_at, 'Открытие')
      const closes = timeError(raw.closes_at, 'Закрытие')
      const errors = [
        ...fieldErrorList('body', {
          name: clinicNameError(raw.name),
          address: clinicAddressError(raw.address),
          phone: phoneError(raw.phone),
          opens_at: opens,
          // Порядок часов — только у двух верных времён: «9:00» и «10:00» как строки сравниваются неверно.
          closes_at: opens || closes ? closes : closesError(raw.opens_at, raw.closes_at),
          work_days: workDaysError(raw.work_days),
        }),
        ...locationErrors(raw.location),
      ]
      if (errors.length > 0) return unprocessable(errors)
      const body = raw as ClinicCreate
      const clinic = newClinic({
        id: state.nextClinicId,
        name: body.name.trim(),
        address: body.address.trim(),
        phone: body.phone,
        opens_at: body.opens_at,
        closes_at: body.closes_at,
        work_days: sortedDays(body.work_days),
        location: body.location ?? null,
      })
      state.nextClinicId += 1
      state.clinics.push(clinic)
      return HttpResponse.json(toAdminClinic(state, clinic), { status: 201 })
    })
  }),

  http.get('*/api/admin/clinics/:id', ({ request, params }) => {
    const state = readServer()
    const account = authorizeAdmin(state, request)
    if (account instanceof Response) return account
    const clinic = findClinic(state, params.id)
    return clinic ? HttpResponse.json(toAdminClinic(state, clinic)) : clinicNotFound()
  }),

  http.patch('*/api/admin/clinics/:id', async ({ request, params }) => {
    const raw = await readBody(request)
    return updateServer((state) => {
      const account = authorizeAdmin(state, request)
      if (account instanceof Response) return account
      // Проверяются только присланные поля.
      const sent = (field: string) => field in raw
      const errors = [
        ...fieldErrorList('body', {
          name: sent('name') ? clinicNameError(raw.name) : null,
          address: sent('address') ? clinicAddressError(raw.address) : null,
          phone: sent('phone') ? phoneError(raw.phone) : null,
          opens_at: sent('opens_at') ? timeError(raw.opens_at, 'Открытие') : null,
          closes_at: sent('closes_at') ? timeError(raw.closes_at, 'Закрытие') : null,
          work_days: sent('work_days') ? workDaysError(raw.work_days) : null,
        }),
        // null у точки — не ошибка, а «убрать точку» (Р-67).
        ...locationErrors(raw.location),
      ]
      if (errors.length > 0) return unprocessable(errors)
      const clinic = findClinic(state, params.id)
      if (!clinic) return clinicNotFound()
      const body = raw as ClinicUpdate
      // Открытие раньше закрытия — по итоговым значениям: новое + сохранённое.
      const order = validateBody({
        closes_at: closesError(body.opens_at ?? clinic.opens_at, body.closes_at ?? clinic.closes_at),
      })
      if (order) return order
      // null не пройдёт проверку выше: бэкенд отвечает 422, как и мок.
      if (body.name != null) clinic.name = body.name.trim()
      if (body.address != null) clinic.address = body.address.trim()
      if (body.phone != null) clinic.phone = body.phone
      if (body.opens_at != null) clinic.opens_at = body.opens_at
      if (body.closes_at != null) clinic.closes_at = body.closes_at
      if (body.work_days != null) clinic.work_days = sortedDays(body.work_days)
      if (body.location !== undefined) clinic.location = body.location
      return HttpResponse.json(toAdminClinic(state, clinic))
    })
  }),

  http.post('*/api/admin/clinics/:id/archive', ({ request, params }) =>
    updateServer((state) => {
      const account = authorizeAdmin(state, request)
      if (account instanceof Response) return account
      const clinic = findClinic(state, params.id)
      if (!clinic) return clinicNotFound()
      // Повторное скрытие ничего не отменяет второй раз.
      if (clinic.archived_at !== null) {
        return HttpResponse.json({ clinic: toAdminClinic(state, clinic), cancelled_appointments: 0 })
      }
      const cancelled = clinic.futureAppointments
      clinic.archived_at = new Date().toISOString()
      clinic.futureAppointments = 0
      // Настоящие записи владельцев (этап 7) тоже отменяются; число в ответе — по счётчику seed (MockClinic).
      const vetIds = new Set(state.vets.filter((vet) => vet.clinic_id === clinic.id).map((vet) => vet.id))
      for (const appointment of cancelFutureAppointments(state, (item) => vetIds.has(item.vet_id))) {
        notifyAppointment(state, appointment, 'cancelledClinicUnavailable')
      }
      const clinicAccount = accountOf(state, clinic)
      if (clinicAccount) {
        clinicAccount.is_active = false
        revokeUserTokens(state, clinicAccount.id)
      }
      return HttpResponse.json({ clinic: toAdminClinic(state, clinic), cancelled_appointments: cancelled })
    }),
  ),

  http.post('*/api/admin/clinics/:id/restore', ({ request, params }) =>
    updateServer((state) => {
      const account = authorizeAdmin(state, request)
      if (account instanceof Response) return account
      const clinic = findClinic(state, params.id)
      if (!clinic) return clinicNotFound()
      clinic.archived_at = null
      const clinicAccount = accountOf(state, clinic)
      if (clinicAccount) clinicAccount.is_active = true
      return HttpResponse.json(toAdminClinic(state, clinic))
    }),
  ),

  http.post('*/api/admin/clinics/:id/account', async ({ request, params }) => {
    const raw = await readBody(request)
    return updateServer((state) => {
      const account = authorizeAdmin(state, request)
      if (account instanceof Response) return account
      const invalid = validateBody({ email: emailError(raw.email) })
      if (invalid) return invalid
      const clinic = findClinic(state, params.id)
      if (!clinic) return clinicNotFound()
      const email = (raw as ClinicAccountCreate).email.trim()
      if (accountOf(state, clinic) || findAccount(state, email)) return conflict('У клиники уже есть аккаунт или email занят')
      const temporaryPassword = newTemporaryPassword()
      // Имя не копируется: toUser берёт название клиники при каждом ответе (Р-35).
      const created = newAccount({
        id: state.nextUserId,
        email,
        password: temporaryPassword,
        role: 'clinic',
        must_change_password: true,
        // Аккаунт скрытой клиники сразу заблокирован, как после скрытия.
        is_active: clinic.archived_at === null,
        clinic_id: clinic.id,
      })
      state.nextUserId += 1
      state.accounts.push(created)
      return HttpResponse.json({ user: toUser(state, created), temporary_password: temporaryPassword }, { status: 201 })
    })
  }),

  http.post('*/api/admin/clinics/:id/account/reset-password', ({ request, params }) =>
    updateServer((state) => {
      const account = authorizeAdmin(state, request)
      if (account instanceof Response) return account
      const clinic = findClinic(state, params.id)
      if (!clinic) return clinicNotFound()
      const clinicAccount = accountOf(state, clinic)
      if (!clinicAccount) return notFound('У клиники нет аккаунта')
      const temporaryPassword = newTemporaryPassword()
      clinicAccount.password = temporaryPassword
      clinicAccount.must_change_password = true
      revokeUserTokens(state, clinicAccount.id)
      // Пауза после неудачных попыток снимается: клиника войдёт с новым временным паролем сразу.
      clearFailures(state, clinicAccount.email)
      return HttpResponse.json({ temporary_password: temporaryPassword })
    }),
  ),
]
