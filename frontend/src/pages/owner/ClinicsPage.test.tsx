import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'
import { server } from '../../mocks/node'
import { articleTitles } from '../../test/queries'
import { renderRoute } from '../../test/route'

vi.mock('../../features/map', () => import('../../test/map-stub'))

describe('ClinicsPage', () => {
  it('список — активные клиники по названию; на карте — только с точкой, без точки — «Нет на карте»', async () => {
    renderRoute('/clinics')
    const list = await screen.findByRole('list', { name: 'Список клиник' })
    expect(articleTitles(list)).toEqual(['ВетДоктор', 'Зоовет', 'Клиника «Новая»'])
    const map = screen.getByRole('region', { name: 'Карта клиник' })
    expect(within(map).getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Метка: ВетДоктор',
      'Метка: Клиника «Новая»',
    ])
    const zoovet = within(list).getByRole('article', { name: 'Зоовет' })
    expect(within(zoovet).getByText('Нет на карте')).toBeInTheDocument()
    expect(within(zoovet).queryByRole('button', { name: /^На карте/ })).not.toBeInTheDocument()
    expect(within(zoovet).getByRole('link', { name: 'Подробнее: Зоовет' })).toHaveAttribute('href', '/clinics/4')
    const vetdoctor = within(list).getByRole('article', { name: 'ВетДоктор' })
    expect(within(vetdoctor).getByText('ул. Ленина, 10')).toBeInTheDocument()
    expect(within(vetdoctor).getByText('Пн–Сб, 09:00–20:00 · +7 999 000-00-00')).toBeInTheDocument()
  })

  it('«На карте» в списке выбирает метку и открывает подсказку со ссылкой в карточку', async () => {
    const { user } = renderRoute('/clinics')
    await user.click(await screen.findByRole('button', { name: 'На карте: ВетДоктор' }))
    expect(screen.getByRole('button', { name: 'На карте: ВетДоктор' })).toHaveAttribute('aria-pressed', 'true')
    const map = screen.getByRole('region', { name: 'Карта клиник' })
    expect(within(map).getByRole('button', { name: 'Метка: ВетДоктор' })).toHaveAttribute('aria-pressed', 'true')
    expect(within(map).getByRole('link', { name: 'Подробнее: ВетДоктор' })).toHaveAttribute('href', '/clinics/2')
  })

  it('клик по метке выделяет клинику в списке', async () => {
    const { user } = renderRoute('/clinics')
    await user.click(await screen.findByRole('button', { name: 'Метка: Клиника «Новая»' }))
    expect(screen.getByRole('button', { name: 'На карте: Клиника «Новая»' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'На карте: ВетДоктор' })).toHaveAttribute('aria-pressed', 'false')
  })

  it('ошибка загрузки — «Повторить» загружает снова', async () => {
    server.use(http.get('*/api/clinics', () => HttpResponse.json({ detail: 'Ошибка' }, { status: 500 }), { once: true }))
    const { user } = renderRoute('/clinics')
    await user.click(await screen.findByRole('button', { name: 'Повторить' }))
    expect(await screen.findByRole('list', { name: 'Список клиник' })).toBeInTheDocument()
  })

  it('нет активных клиник — пустое состояние', async () => {
    server.use(http.get('*/api/clinics', () => HttpResponse.json([])))
    renderRoute('/clinics')
    expect(await screen.findByText('Сейчас нет клиник')).toBeInTheDocument()
  })
})
