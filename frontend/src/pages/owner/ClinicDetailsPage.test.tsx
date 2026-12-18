import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'
import { bookingVetsQuery } from '../../api/queries'
import { server } from '../../mocks/node'
import { renderRoute } from '../../test/route'

vi.mock('../../features/map', () => import('../../test/map-stub'))

describe('Карточка клиники владельца', () => {
  it('«Подробнее» открывает контакты и одну метку, «Все клиники» возвращает к списку', async () => {
    const { user } = renderRoute('/clinics')
    await user.click(await screen.findByRole('link', { name: 'Подробнее: ВетДоктор' }))
    expect(await screen.findByRole('heading', { name: 'ВетДоктор', level: 1 })).toBeInTheDocument()
    const info = within(screen.getByRole('region', { name: 'Контакты и график' }))
    expect(info.getByText('ул. Ленина, 10')).toBeInTheDocument()
    expect(info.getByText('Пн–Сб, 09:00–20:00')).toBeInTheDocument()
    expect(info.getByRole('link', { name: '+7 999 000-00-00' })).toHaveAttribute('href', 'tel:+79990000000')
    const map = within(info.getByRole('region', { name: 'Клиника на карте' }))
    expect(map.getAllByRole('button')).toHaveLength(1)
    expect(map.getByRole('button', { name: 'Метка: ВетДоктор' })).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Все клиники' }))
    expect(await screen.findByRole('list', { name: 'Список клиник' })).toBeInTheDocument()
  })

  it('в карточке виден отпуск, в списке для записи этого врача нет', async () => {
    const { queryClient } = renderRoute('/clinics/2')
    const doctors = within(await screen.findByRole('region', { name: 'Врачи клиники' }))
    const rows = await doctors.findAllByRole('listitem')
    expect(rows).toHaveLength(3)
    expect(rows[0]).toHaveTextContent('Ким Елена Викторовна')
    expect(rows[1]).toHaveTextContent('Петров Павел Петрович')
    expect(rows[2]).toHaveTextContent('Соколова Мария Андреевна')
    expect(rows[2]).toHaveTextContent('хирург')
    expect(rows[2]).toHaveTextContent('В отпуске')
    expect(doctors.getAllByText('В отпуске')).toHaveLength(1)
    expect(doctors.queryByText('Орлов Дмитрий Сергеевич')).not.toBeInTheDocument()
    const bookable = await queryClient.fetchQuery(bookingVetsQuery(2))
    expect(bookable.map((vet) => vet.id)).toEqual([6, 4])
  })

  it('«Зоовет» без точки показывает контакты и врачей без карты', async () => {
    renderRoute('/clinics/4')
    expect(await screen.findByText('Белова Ольга Игоревна')).toBeInTheDocument()
    expect(screen.getByText('ул. Садовая, 21')).toBeInTheDocument()
    expect(screen.getByText('Ежедневно, 08:00–22:00')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Клиника на карте' })).not.toBeInTheDocument()
  })

  it('показывает пустой список врачей и сохраняет контакты', async () => {
    server.use(http.get('*/api/clinics/2/vets', () => HttpResponse.json([])))
    renderRoute('/clinics/2')
    expect(await screen.findByText('Список врачей пока пуст')).toBeInTheDocument()
    expect(screen.getByText('ул. Ленина, 10')).toBeInTheDocument()
  })

  it.each(['5', '999', 'abc', '0'])('скрытая клиника или неверный ID %s', async (id) => {
    renderRoute(`/clinics/${id}`)
    expect(await screen.findByRole('heading', { name: 'Клиника не найдена' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Контакты и график' })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Врачи клиники' })).not.toBeInTheDocument()
  })

  it('если клинику скрыли между запросами, убирает контакты', async () => {
    server.use(http.get('*/api/clinics/2/vets', () => HttpResponse.json({ detail: 'Скрыта' }, { status: 404 })))
    renderRoute('/clinics/2')
    expect(await screen.findByRole('heading', { name: 'Клиника не найдена' })).toBeInTheDocument()
    expect(screen.queryByText('ул. Ленина, 10')).not.toBeInTheDocument()
  })

  it.each(['', '/vets'])('после ошибки 500 повторяет запрос /clinics/2%s', async (suffix) => {
    server.use(http.get(`*/api/clinics/2${suffix}`, () => HttpResponse.json({}, { status: 500 }), { once: true }))
    const { user } = renderRoute('/clinics/2')
    await user.click(await screen.findByRole('button', { name: 'Повторить' }))
    expect(await screen.findByText('Петров Павел Петрович')).toBeInTheDocument()
  })
})
