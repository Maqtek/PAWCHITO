import type { ReactNode } from 'react'
import type { Clinic, ClinicLocation } from '../../api/schema'

export type MapClinic = Pick<Clinic, 'id' | 'name' | 'location'>

export interface ClinicMapProps {
  /** Клиники; без точки на карту не попадают. */
  clinics: MapClinic[]
  /** Выбранная клиника: карта показывает её метку и открывает подсказку. */
  selectedId?: number | null
  onSelect?: (clinicId: number) => void
  /** Содержимое подсказки у метки; без него подсказки нет. */
  renderPopup?: (clinicId: number) => ReactNode
  /** Подпись области карты для скринридера. */
  label: string
  /** Размер задаёт страница: своей высоты у карты нет. */
  className?: string
}

export interface LocationPickerProps {
  value: ClinicLocation | null
  onChange: (value: ClinicLocation | null) => void
  /** Подпись области карты для скринридера. */
  label: string
}

/** Клиника с точкой — та, что попадает на карту. */
export interface LocatedClinic {
  id: number
  name: string
  location: ClinicLocation
}
