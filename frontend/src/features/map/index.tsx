import { lazy, Suspense } from 'react'
import { Spinner } from '../../components/ui'
import { cn } from '../../lib/cn'
import type { ClinicMapProps, LocationPickerProps } from './types'

// Leaflet — в отдельном чанке: грузится только на страницах с картой.
const ClinicMapView = lazy(() => import('./ClinicMapView'))
const LocationPickerView = lazy(() => import('./LocationPickerView'))

function MapPlaceholder({ className }: { className?: string }) {
  return (
    <div className={cn('grid place-items-center rounded-card border border-line bg-surface-muted', className)}>
      <Spinner label="Загружаем карту" />
    </div>
  )
}

/** Карта клиник. Страницы берут карту только отсюда — Leaflet за пределами модуля запрещён (Р-69). */
export function ClinicMap(props: ClinicMapProps) {
  return (
    <Suspense fallback={<MapPlaceholder className={props.className} />}>
      <ClinicMapView {...props} />
    </Suspense>
  )
}

/** Выбор точки клиники: клик ставит метку, метку можно перетащить, точку — убрать. */
export function LocationPicker(props: LocationPickerProps) {
  return (
    <Suspense fallback={<MapPlaceholder className="h-64" />}>
      <LocationPickerView {...props} />
    </Suspense>
  )
}

export type { ClinicMapProps, LocationPickerProps, MapClinic } from './types'
