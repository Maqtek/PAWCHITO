import { clinicLimits } from '../api/limits'
import { fieldError, isObject, type FieldError } from './http-utils'
import { textError } from './text-validation'

const TIME = /^([01]\d|2[0-3]):(00|30)$/
const PHONE = /^\+7\d{10}$/

export const clinicNameError = (value: unknown) => textError(value, 'Название', clinicLimits.nameMax)
export const clinicAddressError = (value: unknown) => textError(value, 'Адрес', clinicLimits.addressMax)

export function phoneError(value: unknown): string | null {
  if (typeof value !== 'string') return 'Телефон: ожидается строка'
  return PHONE.test(value) ? null : 'Телефон: +7 и 10 цифр'
}

/** Часы с шагом 30 минут — по сетке слотов. */
export function timeError(value: unknown, label: string): string | null {
  if (typeof value !== 'string') return `${label}: ожидается строка`
  return TIME.test(value) ? null : `${label}: время ЧЧ:ММ с шагом 30 минут`
}

/** ЧЧ:ММ одинаковой длины сравниваются как строки. */
export function closesError(opens: unknown, closes: unknown): string | null {
  return typeof opens === 'string' && typeof closes === 'string' && opens >= closes ? 'Закрытие — позже открытия' : null
}

/** Как StrictInt на бэке: строки и true/false — не дни. 1.0 из JSON в JS не отличить от 1 — это проверяет только бэк. */
export function workDaysError(value: unknown): string | null {
  if (!Array.isArray(value) || value.length === 0) return 'Нужен хотя бы один рабочий день'
  if (!value.every((day) => Number.isInteger(day) && day >= 1 && day <= 7)) return 'Рабочие дни — числа от 1 до 7'
  return new Set(value).size === value.length ? null : 'Рабочие дни не должны повторяться'
}

/** Координата — конечное число в пределах ±limit; строки и true/false — не числа, как у Pydantic. */
function coordinateError(value: unknown, label: string, limit: number): string | null {
  if (typeof value !== 'number' || !Number.isFinite(value)) return `${label}: ожидается число`
  return Math.abs(value) <= limit ? null : `${label}: от −${limit} до ${limit}`
}

/** Точка клиники (Р-67): нет поля или null — точки нет; иначе lat и lng — числа в диапазоне. */
export function locationErrors(value: unknown): FieldError[] {
  if (value === undefined || value === null) return []
  if (!isObject(value)) return [fieldError(['body', 'location'], 'Точка: объект {lat, lng} или null')]
  const checks: [string, string | null][] = [
    ['lat', coordinateError(value.lat, 'Широта', 90)],
    ['lng', coordinateError(value.lng, 'Долгота', 180)],
  ]
  return checks
    .filter((entry): entry is [string, string] => entry[1] !== null)
    .map(([field, msg]) => fieldError(['body', 'location', field], msg))
}
