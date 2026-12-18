import type { Clinic, ClinicLocation } from '../../api/schema'

/** Центр карты, когда точек нет. */
export const MOSCOW: ClinicLocation = { lat: 55.751244, lng: 37.618423 }

/** Точка клиники; пока бэкенд не отдаёт location (#195), поля нет — это то же, что null. */
export const locationOf = (clinic: Pick<Clinic, 'location'>): ClinicLocation | null => clinic.location ?? null

/** Клик по карте даёт 15 и больше знаков — храним 6, это около 10 см. */
export const roundLocation = (lat: number, lng: number): ClinicLocation => ({
  lat: Number(lat.toFixed(6)),
  lng: Number(lng.toFixed(6)),
})
