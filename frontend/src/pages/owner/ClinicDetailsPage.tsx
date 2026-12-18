import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, CalendarPlus, Clock, MapPin, Phone } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '../../api/errors'
import { bookingClinicQuery, clinicCardVetsQuery } from '../../api/queries'
import type { Clinic } from '../../api/schema'
import { Avatar, Badge, buttonClass, linkClass, LoadError, SectionCard, Spinner } from '../../components/ui'
import { formatPhone, formatSchedule } from '../../features/admin/clinic-format'
import { ClinicMap } from '../../features/map'
import { locationOf } from '../../features/map/location'
import { PageHeader } from '../../layouts/PageHeader'

function ClinicContacts({ clinic }: { clinic: Clinic }) {
  return (
    <SectionCard title="Контакты и график" className="min-w-0">
      <dl className="mt-4 grid gap-4 break-words">
        <div>
          <dt className="flex items-center gap-2 text-sm text-ink-muted">
            <MapPin aria-hidden size={16} /> Адрес
          </dt>
          <dd className="mt-1 pl-6">{clinic.address}</dd>
        </div>
        <div>
          <dt className="flex items-center gap-2 text-sm text-ink-muted">
            <Phone aria-hidden size={16} /> Телефон
          </dt>
          <dd className="mt-1 pl-6">
            <a href={`tel:${clinic.phone}`} className={linkClass}>{formatPhone(clinic.phone)}</a>
          </dd>
        </div>
        <div>
          <dt className="flex items-center gap-2 text-sm text-ink-muted">
            <Clock aria-hidden size={16} /> Рабочие дни и часы
          </dt>
          <dd className="mt-1 pl-6">{formatSchedule(clinic)}</dd>
        </div>
      </dl>
      {locationOf(clinic) !== null && (
        <ClinicMap
          clinics={[clinic]}
          label="Клиника на карте"
          className="mt-5 h-52 sm:h-60"
          renderPopup={() => <strong>{clinic.name}</strong>}
        />
      )}
    </SectionCard>
  )
}

function ClinicNotFound() {
  return <PageHeader title="Клиника не найдена" description="Проверьте ссылку или выберите другую клинику из списка." />
}

function ClinicDetails({ id }: { id: number }) {
  const clinic = useQuery({ ...bookingClinicQuery(id), staleTime: 0 })
  const vets = useQuery({ ...clinicCardVetsQuery(id), enabled: clinic.isSuccess, staleTime: 0 })

  if ([clinic.error, vets.error].some((error) => error instanceof ApiError && error.status === 404)) {
    return <ClinicNotFound />
  }
  if (clinic.isPending) return <Spinner label="Загружаем клинику" />
  if (!clinic.data) return <LoadError title="Не удалось загрузить клинику" onRetry={() => void clinic.refetch()} />

  function doctors() {
    if (vets.isPending) return <Spinner label="Загружаем врачей" />
    if (!vets.data) return <LoadError title="Не удалось загрузить врачей" onRetry={() => void vets.refetch()} />
    const active = vets.data.filter((vet) => vet.archived_at === null)
    if (active.length === 0) return <p className="mt-3 text-ink-muted">Список врачей пока пуст</p>
    return (
      <ul className="mt-2 divide-y divide-line">
        {active.map((vet) => (
          <li key={vet.id} className="flex items-start gap-3 py-4 last:pb-0">
            <Avatar name={vet.full_name} className="bg-primary-soft text-primary" />
            <div className="min-w-0 flex-1 break-words">
              <p className="font-bold">{vet.full_name}</p>
              {vet.specialization && <p className="text-sm text-ink-muted">{vet.specialization}</p>}
              {vet.on_vacation && <Badge tone="butter" className="mt-2">В отпуске</Badge>}
            </div>
          </li>
        ))}
      </ul>
    )
  }

  return (
    <>
      <PageHeader
        eyebrow="Ветеринар"
        title={clinic.data.name}
        actions={
          <Link to={`/appointments/new?clinic=${clinic.data.id}`} className={buttonClass()}>
            <CalendarPlus aria-hidden className="size-4" />
            Записаться
          </Link>
        }
      />
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <ClinicContacts clinic={clinic.data} />
        <SectionCard title="Врачи клиники" className="min-w-0">{doctors()}</SectionCard>
      </div>
    </>
  )
}

export function ClinicDetailsPage() {
  const { clinicId = '' } = useParams()
  const id = Number(clinicId)
  const valid = /^[1-9]\d*$/.test(clinicId) && Number.isSafeInteger(id)
  return (
    <>
      <Link to="/clinics" className={`${linkClass} mb-4 inline-flex items-center gap-2`}>
        <ArrowLeft aria-hidden size={17} /> Все клиники
      </Link>
      {valid ? <ClinicDetails id={id} /> : <ClinicNotFound />}
    </>
  )
}
