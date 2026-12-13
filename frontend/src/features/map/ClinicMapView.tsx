import L from 'leaflet'
import { useEffect, useMemo, useRef, type RefObject } from 'react'
import { MapContainer, Marker, Popup, TileLayer, useMap } from 'react-leaflet'
import type { ClinicLocation } from '../../api/schema'
import { cn } from '../../lib/cn'
import { CITY_ZOOM, CLINIC_ZOOM, markerIcon, TILE_ATTRIBUTION, TILE_REFERRER_POLICY, TILE_URL } from './leaflet-setup'
import { locationOf, MOSCOW } from './location'
import type { ClinicMapProps, LocatedClinic } from './types'

/** Масштаб под все метки. Контейнер без размера (скрыт, jsdom) пропускаем: fitBounds посчитал бы масштаб из нулей. */
function FitToClinics({ points }: { points: ClinicLocation[] }) {
  const map = useMap()
  useEffect(() => {
    const size = map.getSize()
    if (size.x === 0 || size.y === 0 || points.length === 0) return
    if (points.length === 1) map.setView(points[0], CLINIC_ZOOM)
    else map.fitBounds(L.latLngBounds(points.map((point) => [point.lat, point.lng])), { padding: [32, 32] })
  }, [map, points])
  return null
}

/** Выбранная клиника — в центре, её подсказка открыта. */
function FocusSelected({ selected, markers }: { selected: LocatedClinic | undefined; markers: RefObject<Map<number, L.Marker>> }) {
  const map = useMap()
  useEffect(() => {
    if (!selected) return
    map.setView(selected.location, Math.max(map.getZoom(), CLINIC_ZOOM))
    markers.current.get(selected.id)?.openPopup()
  }, [map, selected, markers])
  return null
}

export default function ClinicMapView({ clinics, selectedId = null, onSelect, renderPopup, label, className }: ClinicMapProps) {
  const located = useMemo(
    () =>
      clinics.flatMap((clinic): LocatedClinic[] => {
        const location = locationOf(clinic)
        return location ? [{ id: clinic.id, name: clinic.name, location }] : []
      }),
    [clinics],
  )
  const points = useMemo(() => located.map((clinic) => clinic.location), [located])
  const selected = useMemo(() => located.find((clinic) => clinic.id === selectedId), [located, selectedId])
  const markers = useRef(new Map<number, L.Marker>())

  return (
    // isolate: слои Leaflet (z-index 400–1000) остаются внутри карты и не перекрывают шапку и нижнее меню.
    <section aria-label={label} className={cn('isolate overflow-hidden rounded-card border border-line', className)}>
      {/* Без масштаба колесом: карта стоит на странице со списком, и колесо должно прокручивать страницу. */}
      <MapContainer center={MOSCOW} zoom={CITY_ZOOM} scrollWheelZoom={false} className="size-full">
        <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} referrerPolicy={TILE_REFERRER_POLICY} />
        <FitToClinics points={points} />
        {located.map((clinic) => (
          <Marker
            key={clinic.id}
            position={clinic.location}
            title={clinic.name}
            alt={clinic.name}
            icon={markerIcon(clinic.id === selectedId)}
            ref={(marker) => {
              if (marker) markers.current.set(clinic.id, marker)
              else markers.current.delete(clinic.id)
            }}
            eventHandlers={{ click: () => onSelect?.(clinic.id) }}
          >
            {renderPopup && <Popup>{renderPopup(clinic.id)}</Popup>}
          </Marker>
        ))}
        {/* После меток: эффекты идут по порядку, и метки к этому моменту уже на карте — иначе openPopup ничего не делает. */}
        <FocusSelected selected={selected} markers={markers} />
      </MapContainer>
    </section>
  )
}
