import type { ClinicMapProps, LocationPickerProps } from '../features/map'
import { locationOf } from '../features/map/location'

// Подмена модуля карты в тестах страниц — Leaflet в jsdom не нужен:
// vi.mock('../../features/map', () => import('../../test/map-stub'))

/** Метки — кнопки «Метка: …»; подсказка выбранной клиники — внутри области карты, как у настоящей. */
export function ClinicMap({ clinics, selectedId = null, onSelect, renderPopup, label }: ClinicMapProps) {
  return (
    <section aria-label={label}>
      <ul>
        {clinics
          .filter((clinic) => locationOf(clinic) !== null)
          .map((clinic) => (
            <li key={clinic.id}>
              <button type="button" aria-pressed={clinic.id === selectedId} onClick={() => onSelect?.(clinic.id)}>
                Метка: {clinic.name}
              </button>
              {clinic.id === selectedId && renderPopup?.(clinic.id)}
            </li>
          ))}
      </ul>
    </section>
  )
}

export function LocationPicker({ value, onChange, label }: LocationPickerProps) {
  return (
    <section aria-label={label}>
      <p>{value ? `Точка: ${value.lat}, ${value.lng}` : 'Точка не задана'}</p>
      <button type="button" onClick={() => onChange({ lat: 55.75, lng: 37.62 })}>
        Поставить точку
      </button>
      <button type="button" disabled={!value} onClick={() => onChange(null)}>
        Убрать точку
      </button>
    </section>
  )
}
