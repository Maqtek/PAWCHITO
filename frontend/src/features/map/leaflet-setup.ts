import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

export const TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
/** Подпись обязательна по правилам OpenStreetMap. */
export const TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
/** Caddy отдаёт Referrer-Policy: same-origin, а тайлы OSM без Referer могут не отдаваться (Р-69). */
export const TILE_REFERRER_POLICY = 'strict-origin-when-cross-origin' as const

/** Город целиком и одна клиника. */
export const CITY_ZOOM = 11
export const CLINIC_ZOOM = 15

/** Метка в цветах UI-кита: стандартные картинки маркера Leaflet теряются в сборке Vite. */
export function markerIcon(selected: boolean): L.DivIcon {
  const size = selected ? 32 : 24
  return L.divIcon({
    className: '',
    html: `<span class="block size-full rounded-full border-[3px] border-white bg-primary shadow-card${selected ? ' ring-4 ring-primary/40' : ''}"></span>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -size / 2],
  })
}
