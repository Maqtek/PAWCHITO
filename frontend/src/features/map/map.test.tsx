import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import ClinicMapView from './ClinicMapView'
import LocationPickerView from './LocationPickerView'
import { roundLocation } from './location'

const CLINICS = [
  { id: 2, name: 'ВетДоктор', location: { lat: 55.7601, lng: 37.6186 } },
  { id: 3, name: 'Клиника «Новая»', location: { lat: 55.7812, lng: 37.6334 } },
  { id: 4, name: 'Зоовет', location: null },
]

describe('ClinicMap', () => {
  it('метки — только у клиник с точкой; клик по метке выбирает клинику', () => {
    const onSelect = vi.fn()
    render(<ClinicMapView clinics={CLINICS} onSelect={onSelect} label="Карта клиник" className="h-80" />)
    expect(screen.getByRole('region', { name: 'Карта клиник' })).toBeInTheDocument()
    expect(screen.getByTitle('ВетДоктор')).toBeInTheDocument()
    expect(screen.getByTitle('Клиника «Новая»')).toBeInTheDocument()
    expect(screen.queryByTitle('Зоовет')).not.toBeInTheDocument()
    fireEvent.click(screen.getByTitle('Клиника «Новая»'))
    expect(onSelect).toHaveBeenCalledWith(3)
  })

  it('выбранная клиника — подсказка открыта', () => {
    render(
      <ClinicMapView
        clinics={CLINICS}
        selectedId={2}
        renderPopup={(id) => <a href={`/clinics/${id}`}>Подробнее</a>}
        label="Карта клиник"
      />,
    )
    expect(screen.getByRole('link', { name: 'Подробнее' })).toHaveAttribute('href', '/clinics/2')
  })
})

describe('LocationPicker', () => {
  it('карта открылась из скрытого окна — клик в центре даёт координаты исходной метки', () => {
    let resize: () => void
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback: () => void) {
        resize = callback
      }
      observe() {}
      disconnect() {}
    })
    try {
      const onChange = vi.fn()
      const point = { lat: 0, lng: 0 }
      const { container } = render(<LocationPickerView value={point} onChange={onChange} label="Точка клиники" />)
      const map = container.querySelector('.leaflet-container') as HTMLElement
      Object.defineProperties(map, { clientWidth: { value: 400 }, clientHeight: { value: 250 } })
      resize!()
      fireEvent.click(map, { clientX: 200, clientY: 125 })
      expect(onChange).toHaveBeenCalledWith(point)
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('клик по карте ставит точку с 6 знаками; «Убрать точку» — null', async () => {
    const onChange = vi.fn()
    const { container, rerender } = render(<LocationPickerView value={null} onChange={onChange} label="Точка клиники" />)
    expect(screen.getByText('Точка не задана')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Убрать точку' })).toBeDisabled()

    fireEvent.click(container.querySelector('.leaflet-container') as HTMLElement, { clientX: 10, clientY: 10 })
    const picked = onChange.mock.calls[0][0] as { lat: number; lng: number }
    expect(Number.isFinite(picked.lat) && Number.isFinite(picked.lng)).toBe(true)
    expect(picked).toEqual(roundLocation(picked.lat, picked.lng))

    rerender(<LocationPickerView value={{ lat: 55.75, lng: 37.62 }} onChange={onChange} label="Точка клиники" />)
    expect(screen.getByTitle('Точка клиники')).toBeInTheDocument()
    expect(screen.getByText('55.750000, 37.620000')).toBeInTheDocument()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Убрать точку' }))
    expect(onChange).toHaveBeenLastCalledWith(null)
  })
})

describe('roundLocation', () => {
  it('6 знаков после запятой', () => {
    expect(roundLocation(55.123456789, 37.987654321)).toEqual({ lat: 55.123457, lng: 37.987654 })
  })
})
