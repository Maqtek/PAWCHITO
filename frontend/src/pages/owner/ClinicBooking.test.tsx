import { fireEvent, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { server } from '../../mocks/node'
import { readServer } from '../../mocks/server-state'
import { setSeedClock } from '../../test/clock'
import { recordRequests } from '../../test/requests'
import { renderRoute } from '../../test/route'

vi.mock('../../features/map', () => import('../../test/map-stub'))

beforeEach(() => setSeedClock('owner'))

describe('Запись из карточки клиники (Р-68)', () => {
  it('«Записаться» открывает выбор врача и позволяет отправить заявку в выбранную клинику', async () => {
    const { user } = renderRoute('/clinics/2')
    await screen.findByText('В отпуске')
    const link = screen.getByRole('link', { name: 'Записаться' })
    expect(link).toHaveAttribute('href', '/appointments/new?clinic=2')
    await user.click(link)
    expect(await screen.findByRole('heading', { name: 'Шаг 2 из 4. Врач' })).toBeInTheDocument()
    const petrov = await screen.findByRole('button', { name: 'Выбрать: Петров Павел Петрович' })
    expect(screen.queryByText('Соколова Мария Андреевна')).not.toBeInTheDocument()
    await user.click(petrov)
    await user.click(await screen.findByRole('button', { name: '09:30' }))
    expect(await screen.findByText('ВетДоктор, ул. Ленина, 10')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Причина обращения'), 'Плановый осмотр')
    await user.click(screen.getByRole('button', { name: 'Записаться' }))
    await screen.findByText('Заявка отправлена. Клиника подтвердит запись — статус появится здесь.')
    expect(readServer().appointments.at(-1)).toMatchObject({ vet_id: 4, pet_id: 10, status: 'requested' })
  })

  it('«Другая клиника» возвращает к списку и сбрасывает предыдущую дату', async () => {
    const { user } = renderRoute('/appointments/new?clinic=2')
    await user.click(await screen.findByRole('button', { name: 'Выбрать: Ким Елена Викторовна' }))
    fireEvent.change(await screen.findByLabelText('Дата'), { target: { value: '2026-10-30' } })
    await user.click(screen.getByRole('button', { name: 'Другой врач' }))
    await user.click(await screen.findByRole('button', { name: 'Другая клиника' }))
    expect(await screen.findByRole('heading', { name: 'Шаг 1 из 4. Клиника' })).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Выбрать: Зоовет' }))
    await user.click(await screen.findByRole('button', { name: 'Выбрать: Белова Ольга Игоревна' }))
    expect(await screen.findByLabelText('Дата')).toHaveValue('2026-10-28')
  })

  it.each(['5', '999', 'abc', '', '2&clinic=4'])('недоступная или неверная клиника «%s» — первый шаг', async (id) => {
    const vets = recordRequests('get', '*/api/clinics/:id/vets')
    renderRoute(`/appointments/new?clinic=${id}`)
    expect(await screen.findByRole('heading', { name: 'Шаг 1 из 4. Клиника' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Выбрать: Зоовет' })).toBeInTheDocument()
    expect(screen.queryByText('Айболит')).not.toBeInTheDocument()
    expect(vets.count).toBe(0)
  })

  it('после ошибки загрузки списка повторно проверяет клинику из ссылки', async () => {
    server.use(http.get('*/api/clinics', () => HttpResponse.json({}, { status: 500 }), { once: true }))
    const { user } = renderRoute('/appointments/new?clinic=4')
    await user.click(await screen.findByRole('button', { name: 'Повторить' }))
    expect(await screen.findByRole('button', { name: 'Выбрать: Белова Ольга Игоревна' })).toBeInTheDocument()
  })
})
