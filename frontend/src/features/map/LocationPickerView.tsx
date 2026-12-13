import type L from 'leaflet'
import { MapContainer, Marker, TileLayer, useMapEvents } from 'react-leaflet'
import type { ClinicLocation } from '../../api/schema'
import { Button } from '../../components/ui'
import { CITY_ZOOM, CLINIC_ZOOM, markerIcon, TILE_ATTRIBUTION, TILE_REFERRER_POLICY, TILE_URL } from './leaflet-setup'
import { MOSCOW, roundLocation } from './location'
import type { LocationPickerProps } from './types'

/** Точка из координат Leaflet: долгота приводится к −180…180 — карту можно прокрутить через линию перемены дат. */
const toLocation = (latlng: L.LatLng): ClinicLocation => {
  const wrapped = latlng.wrap()
  return roundLocation(wrapped.lat, wrapped.lng)
}

function PickOnClick({ onPick }: { onPick: (location: ClinicLocation) => void }) {
  useMapEvents({ click: (event) => onPick(toLocation(event.latlng)) })
  return null
}

export default function LocationPickerView({ value, onChange, label }: LocationPickerProps) {
  return (
    <div className="flex flex-col gap-2">
      {/* isolate: слои Leaflet (z-index 400–1000) не перекрывают окно формы и меню. */}
      <section aria-label={label} className="isolate h-64 overflow-hidden rounded-card border border-line">
        <MapContainer center={value ?? MOSCOW} zoom={value ? CLINIC_ZOOM : CITY_ZOOM} className="size-full">
          <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} referrerPolicy={TILE_REFERRER_POLICY} />
          <PickOnClick onPick={onChange} />
          {value && (
            <Marker
              position={value}
              draggable
              title="Точка клиники"
              alt="Точка клиники"
              icon={markerIcon(true)}
              eventHandlers={{ dragend: (event) => onChange(toLocation((event.target as L.Marker).getLatLng())) }}
            />
          )}
        </MapContainer>
      </section>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-ink-muted">
        <p>{value ? `${value.lat.toFixed(6)}, ${value.lng.toFixed(6)}` : 'Точка не задана'}</p>
        <Button variant="secondary" size="sm" disabled={!value} onClick={() => onChange(null)}>
          Убрать точку
        </Button>
      </div>
      <p className="text-sm text-ink-muted">Нажмите на карту, чтобы поставить точку; метку можно перетащить.</p>
    </div>
  )
}
