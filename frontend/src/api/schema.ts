/**
 * Типы API. Эндпоинты, которые бэкенд уже отдаёт в openapi.json, — из generated/schema.ts
 * (`pnpm gen:api`), остальные написаны вручную по docs/Контракты_Pawchito.md (v1.11)
 * в формате openapi-typescript. `paths` клиента — сгенерированные пути, поверх них ручные:
 * ручной путь перекрывает сгенерированный с тем же адресом. Когда бэкенд реализует эндпоинт,
 * его ручной путь удаляется, а псевдонимы внизу файла переводятся на сгенерированные схемы.
 * Здесь только эндпоинты, которые уже использует фронт.
 */

import type { components as GeneratedComponents, paths as GeneratedPaths } from './generated/schema'

/** Схемы из openapi.json. */
type Generated = GeneratedComponents['schemas']

type Json<T> = { headers: { [name: string]: unknown }; content: { 'application/json': T } }
type NoParams = { query?: never; header?: never; path?: never; cookie?: never }
type PrescriptionPath = { query?: never; header?: never; path: { id: number }; cookie?: never }
type ClinicIdPath = { query?: never; header?: never; path: { clinic_id: number }; cookie?: never }

export interface components {
  schemas: {
    Species: 'dog' | 'cat' | 'other'
    Sex: 'male' | 'female' | 'unknown'
    ConditionKind: 'allergy' | 'chronic'
    /** Аппетит и энергия в дневнике. */
    Level: 'low' | 'normal' | 'high'
    /** Кто внёс запись здоровья: владелец или клиника. */
    DataSource: 'owner' | 'clinic'
    CareStatus: 'routine' | 'attention' | 'treatment' | 'recovery' | 'prevention'
    EventCategory: 'treatment' | 'routine' | 'prevention'
    AppointmentStatus: 'requested' | 'confirmed' | 'completed' | 'cancelled'
    /** Причина обращения: задаёт тип события в календаре (БП §5). */
    AppointmentReason: 'checkup' | 'vaccination' | 'illness' | 'follow_up' | 'other'
    CancelledBy: 'owner' | 'clinic' | 'system'
    ReminderSource: 'prescription' | 'custom'
    ReminderStatus: 'pending' | 'done' | 'skipped'
    /** События из БП §9; перенос (расш.) и итог с изменением данных — этапы 9 и 13. */
    NotificationType: Generated['NotificationType']
    /** UserOut из openapi.json. full_name схема допускает null — имя показывать через displayName. */
    User: Generated['UserOut']
    ClinicRef: Generated['ClinicRef']
    Pet: Generated['PetOut']
    PetCreate: Generated['PetCreate']
    PetUpdate: Generated['PetUpdate']
    PetArchived: Generated['PetArchived']
    /** Особенность здоровья; description: null — комментария нет (Р-44). */
    Condition: Generated['ConditionOut']
    ConditionCreate: Generated['ConditionCreate']
    ConditionUpdate: Generated['ConditionUpdate']
    /** Наблюдение дневника: любое поле, кроме date, может быть null, но хотя бы одно заполнено (Р-45). Вес — в кг. */
    Observation: Generated['ObservationOut']
    ObservationCreate: Generated['ObservationCreate']
    ObservationUpdate: Generated['ObservationUpdate']
    /** Прививка; next_date: null — следующая не запланирована; appointment_id — приём клиники, у владельца — null. */
    Vaccination: Generated['VaccinationOut']
    VaccinationCreate: Generated['VaccinationCreate']
    VaccinationUpdate: Generated['VaccinationUpdate']
    /** Слот врача — 30 минут, время со смещением +03:00. */
    Slot: Generated['SlotOut']
    PetRef: Generated['AppointmentPetRef']
    VetRef: Generated['AppointmentVetRef']
    /** Рецепт: times — ЧЧ:ММ приёмов в день, start_date — YYYY-MM-DD. */
    Prescription: Generated['PrescriptionOut']
    /** Итог приёма — только у завершённой записи (Р-56). */
    AppointmentOutcome: Generated['AppointmentOutcomeOut']
    Appointment: Generated['AppointmentOut']
    AppointmentCreate: Generated['AppointmentCreate']
    /** Тип элемента ленты истории; в один день элементы идут в этом порядке: приём, курс, прививка, наблюдение (Р-66). */
    TimelineItemType: components['schemas']['TimelineItem']['type']
    TimelineItem:
      | Generated['TimelineAppointment']
      | Generated['TimelinePrescription']
      | Generated['TimelineVaccination']
      | Generated['TimelineObservation']
    /** Точка клиники на карте, градусы WGS 84 (Р-67). Описана вручную, пока бэкенд не отдаёт location (#195). */
    Location: { lat: number; lng: number }
    /**
     * Клиника: часы ЧЧ:ММ одинаковы для всех рабочих дней; work_days — 1 (понедельник) … 7 (воскресенье).
     * location необязательно, пока его нет в openapi.json (#195): нет поля — то же, что null, клиники нет на карте.
     */
    Clinic: Generated['ClinicOut'] & { location?: components['schemas']['Location'] | null }
    ClinicAccount: Generated['ClinicAccountOut']
    /** Клиника в админке; future_appointments_count — столько записей отменит скрытие. location — как у Clinic (до #195). */
    AdminClinic: Generated['AdminClinicOut'] & { location?: components['schemas']['Location'] | null }
    /** location необязательно: без него клиника создаётся без точки (Р-67). */
    ClinicCreate: Generated['ClinicIn'] & { location?: components['schemas']['Location'] | null }
    /** location: null убирает точку — исключение из «явный null — 422» (Р-67). */
    ClinicUpdate: Generated['ClinicUpdate'] & { location?: components['schemas']['Location'] | null }
    ClinicAccountCreate: Generated['ClinicAccountIn']
    ClinicAccountCreated: Generated['ClinicAccountCreatedOut']
    TemporaryPassword: Generated['ClinicPasswordResetOut']
    ClinicArchived: Generated['ClinicArchivedOut']
    /** Врач клиники: отпуск — флаг без дат (Р-37); specialization: null — не указана. */
    Vet: Generated['VetOut']
    VetCreate: Generated['VetCreate']
    VetUpdate: Generated['VetUpdate']
    UnreadCount: Generated['UnreadCount']
    /** Текст собирает сервер, link — путь во фронте (Р-55). */
    Notification: Generated['NotificationOut']
    NotificationList: Generated['NotificationList']
    ClinicAppointmentCancel: Generated['ClinicAppointmentCancel']
    /** Карточка питомца для клиники (Р-54). */
    ClinicPetCard: Generated['ClinicPetCard']
    /** start_date можно не передавать — день приёма (Р-56). */
    PrescriptionCreate: Generated['PrescriptionCreate']
    PetUpdateByClinic: Generated['PetUpdateByClinic']
    /** Итог приёма — одной транзакцией (БП §6.1). */
    OutcomeCreate: Generated['OutcomeCreate']
    OutcomeResult: Generated['OutcomeResult']
    /** Клиника меняет только породу, дату рождения и пол (Р-57). */
    ClinicPetUpdate: Generated['ClinicPetUpdate']
    WeightCreate: Generated['WeightCreate']
    PetPhoto: Generated['PetPhoto']
    /** Дело: курса (по рецепту) или своё. `is_overdue` — «Запланировано», а `due_at` прошло (Р-60). */
    Reminder: Generated['ReminderOut']
    ReminderCreate: Generated['ReminderCreate']
    /** next — следующее дело серии; у разового дела и дела курса — null. */
    ReminderMarked: Generated['ReminderMarked']
    PrescriptionProgress: { prescription_id: number; total: number; done: number; skipped: number; pending: number }
    /** Активный курс на главной: дозировка — чтобы курс назывался так же, как его дела (Р-64). */
    HomeCourse: { prescription_id: number; drug: string; dosage: string; total: number; done: number; skipped: number }
    /** Сводка главной (Р-64): today — дела на сегодня вместе с просроченными, по времени. */
    HomeSummary: {
      pet: components['schemas']['Pet']
      active_courses: components['schemas']['HomeCourse'][]
      today: components['schemas']['Reminder'][]
      next_appointment: components['schemas']['Appointment'] | null
    }
    /** Событие календаря — запланированное дело: поля для отметки и удаления без второго запроса (Р-65). */
    CalendarReminderEvent: Generated['CalendarReminderEvent']
    CalendarAppointmentEvent: Generated['CalendarAppointmentEvent']
    CalendarVaccinationEvent: Generated['CalendarVaccinationEvent']
    CalendarEvent: Generated['CalendarOut']['today'][number]
    Calendar: Generated['CalendarOut']
    /** Ответы 4xx, кроме 422: в openapi.json их нет — FastAPI описывает только 422. */
    Error: { detail: string }
    /** Ответ 422 — формат FastAPI, общий для всех эндпоинтов. */
    HTTPValidationError: Generated['HTTPValidationError']
  }
}

type Schemas = components['schemas']

/** Ручные пути: эндпоинты, которых ещё нет в openapi.json, и те, где ответ расходится с контрактом. */
interface ManualPaths {
  // До #195 в openapi.json у тел клиники нет location: тела — ручные, всё остальное — сгенерированное.
  '/admin/clinics': Omit<GeneratedPaths['/admin/clinics'], 'post'> & {
    post: Omit<GeneratedPaths['/admin/clinics']['post'], 'requestBody'> & {
      requestBody: { content: { 'application/json': Schemas['ClinicCreate'] } }
    }
  }
  '/admin/clinics/{clinic_id}': Omit<GeneratedPaths['/admin/clinics/{clinic_id}'], 'patch'> & {
    patch: Omit<GeneratedPaths['/admin/clinics/{clinic_id}']['patch'], 'requestBody'> & {
      requestBody: { content: { 'application/json': Schemas['ClinicUpdate'] } }
    }
  }
  /** Карточка клиники для владельца (Р-68), пока бэкенд её не отдаёт (#196). */
  '/clinics/{clinic_id}': {
    parameters: ClinicIdPath
    get: {
      parameters: ClinicIdPath
      requestBody?: never
      responses: {
        200: Json<Schemas['Clinic']>
        401: Json<Schemas['Error']>
        403: Json<Schemas['Error']>
        404: Json<Schemas['Error']>
      }
    }
  }
  '/prescriptions/{id}/progress': {
    parameters: PrescriptionPath
    get: {
      parameters: PrescriptionPath
      requestBody?: never
      responses: {
        200: Json<Schemas['PrescriptionProgress']>
        401: Json<Schemas['Error']>
        403: Json<Schemas['Error']>
        404: Json<Schemas['Error']>
      }
    }
  }
  '/home/summary': {
    parameters: NoParams
    get: {
      parameters: { query: { pet_id: number }; header?: never; path?: never; cookie?: never }
      requestBody?: never
      responses: {
        200: Json<Schemas['HomeSummary']>
        401: Json<Schemas['Error']>
        403: Json<Schemas['Error']>
        404: Json<Schemas['Error']>
        422: Json<Schemas['HTTPValidationError']>
      }
    }
  }
  // Генератор OpenAPI представляет binary как string, а браузер отправляет Blob в FormData.
  '/clinic/pets/{pet_id}/photo': Omit<GeneratedPaths['/clinic/pets/{pet_id}/photo'], 'put'> & {
    put: Omit<GeneratedPaths['/clinic/pets/{pet_id}/photo']['put'], 'requestBody'> & {
      requestBody: { content: { 'multipart/form-data': { file: Blob } } }
    }
  }
}

export type paths = Omit<GeneratedPaths, keyof ManualPaths> & ManualPaths

export type Role = Generated['UserRole']
export type Species = Schemas['Species']
export type Sex = Schemas['Sex']
export type CareStatus = Schemas['CareStatus']
export type EventCategory = Schemas['EventCategory']
export type AppointmentStatus = Schemas['AppointmentStatus']
export type User = Schemas['User']
export type Token = Generated['TokenOut']
export type Pet = Schemas['Pet']
export type PetCreate = Schemas['PetCreate']
export type PetUpdate = Schemas['PetUpdate']
export type PetArchived = Schemas['PetArchived']
export type ConditionKind = Schemas['ConditionKind']
export type Level = Schemas['Level']
export type DataSource = Schemas['DataSource']
export type Condition = Schemas['Condition']
export type ConditionCreate = Schemas['ConditionCreate']
export type ConditionUpdate = Schemas['ConditionUpdate']
export type Observation = Schemas['Observation']
export type ObservationCreate = Schemas['ObservationCreate']
export type ObservationUpdate = Schemas['ObservationUpdate']
export type Vaccination = Schemas['Vaccination']
export type VaccinationCreate = Schemas['VaccinationCreate']
export type VaccinationUpdate = Schemas['VaccinationUpdate']
export type AppointmentReason = Schemas['AppointmentReason']
export type CancelledBy = Schemas['CancelledBy']
export type Slot = Schemas['Slot']
export type Prescription = Schemas['Prescription']
export type AppointmentOutcome = Schemas['AppointmentOutcome']
export type Appointment = Schemas['Appointment']
export type AppointmentCreate = Schemas['AppointmentCreate']
export type TimelineItemType = Schemas['TimelineItemType']
export type TimelineItem = Schemas['TimelineItem']
export type NotificationType = Schemas['NotificationType']
export type Notification = Schemas['Notification']
export type NotificationList = Schemas['NotificationList']
export type ClinicAppointmentCancel = Schemas['ClinicAppointmentCancel']
export type ClinicPetCard = Schemas['ClinicPetCard']
export type OutcomeCreate = Schemas['OutcomeCreate']
export type OutcomeResult = Schemas['OutcomeResult']
export type ClinicPetUpdate = Schemas['ClinicPetUpdate']
export type WeightCreate = Schemas['WeightCreate']
export type ReminderStatus = Schemas['ReminderStatus']
export type Reminder = Schemas['Reminder']
export type ReminderCreate = Schemas['ReminderCreate']
export type ReminderMarked = Schemas['ReminderMarked']
export type PrescriptionProgress = Schemas['PrescriptionProgress']
export type HomeCourse = Schemas['HomeCourse']
export type HomeSummary = Schemas['HomeSummary']
export type CalendarReminderEvent = Schemas['CalendarReminderEvent']
export type CalendarAppointmentEvent = Schemas['CalendarAppointmentEvent']
export type CalendarVaccinationEvent = Schemas['CalendarVaccinationEvent']
export type CalendarEvent = Schemas['CalendarEvent']
export type Calendar = Schemas['Calendar']
export type LoginRequest = Generated['LoginIn']
export type RegisterRequest = Generated['RegisterIn']
export type RecoverRequest = Generated['RecoverIn']
export type ChangePasswordRequest = Generated['ChangePasswordIn']
export type UserUpdate = Generated['UserUpdate']
export type RecoveryCodeRequest = Generated['RecoveryCodeIn']
export type ValidationError = Generated['ValidationError']
export type Clinic = Schemas['Clinic']
/** Не Location: так называется глобальный тип браузера window.location. */
export type ClinicLocation = Schemas['Location']
export type AdminClinic = Schemas['AdminClinic']
export type ClinicCreate = Schemas['ClinicCreate']
export type ClinicUpdate = Schemas['ClinicUpdate']
export type ClinicAccountCreate = Schemas['ClinicAccountCreate']
export type Vet = Schemas['Vet']
export type VetCreate = Schemas['VetCreate']
export type VetUpdate = Schemas['VetUpdate']
