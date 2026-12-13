import { useQuery } from '@tanstack/react-query'
import { MapPin } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { bookingClinicsQuery } from '../../api/queries'
import type { Clinic } from '../../api/schema'
import { Badge, Button, EmptyState, linkClass, LoadError, Spinner } from '../../components/ui'
import { formatPhone, formatSchedule } from '../../features/admin/clinic-format'
import { ClinicMap } from '../../features/map'
import { locationOf } from '../../features/map/location'
import { PageHeader } from '../../layouts/PageHeader'
import { cn } from '../../lib/cn'

function DetailsLink({ clinic }: { clinic: Clinic }) {
  return (
    <Link to={`/clinics/${clinic.id}`} className={linkClass}>
      Подробнее<span className="sr-only">: {clinic.name}</span>
    </Link>
  )
}

/** Подсказка у метки: коротко о клинике и ссылка в карточку. */
function ClinicPopup({ clinic }: { clinic: Clinic }) {
  return (
    <div className="flex flex-col gap-1 font-sans text-sm">
      <strong className="text-base">{clinic.name}</strong>
      <span>{clinic.address}</span>
      <span>{formatSchedule(clinic)}</span>
      <DetailsLink clinic={clinic} />
    </div>
  )
}

function ClinicListCard({ clinic, selected, onShow }: { clinic: Clinic; selected: boolean; onShow: () => void }) {
  const titleId = useId()
  const located = locationOf(clinic) !== null
  return (
    <article
      aria-labelledby={titleId}
      className={cn('flex flex-col gap-2 rounded-card border bg-surface p-4 shadow-card', selected ? 'border-primary' : 'border-line')}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 id={titleId} className="font-extrabold break-words">
          {clinic.name}
        </h2>
        {!located && <Badge>Нет на карте</Badge>}
      </div>
      <p className="text-sm break-words text-ink-muted">{clinic.address}</p>
      <p className="text-sm text-ink-muted">
        {formatSchedule(clinic)} · {formatPhone(clinic.phone)}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        {located && (
          <Button variant="secondary" size="sm" icon={MapPin} aria-pressed={selected} onClick={onShow}>
            На карте<span className="sr-only">: {clinic.name}</span>
          </Button>
        )}
        <DetailsLink clinic={clinic} />
      </div>
    </article>
  )
}

export function ClinicsPage() {
  const { data: clinics, isPending, refetch } = useQuery(bookingClinicsQuery)
  const [selectedId, setSelectedId] = useState<number | null>(null)

  function content() {
    if (isPending) return <Spinner label="Загружаем клиники" />
    if (!clinics) return <LoadError title="Не удалось загрузить клиники" onRetry={() => void refetch()} />
    if (clinics.length === 0) return <EmptyState title="Сейчас нет клиник" description="Загляните позже." />
    const byId = new Map(clinics.map((clinic) => [clinic.id, clinic]))
    return (
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <ClinicMap
          clinics={clinics}
          selectedId={selectedId}
          onSelect={setSelectedId}
          renderPopup={(clinicId) => {
            const clinic = byId.get(clinicId)
            return clinic && <ClinicPopup clinic={clinic} />
          }}
          label="Карта клиник"
          className="h-80 lg:sticky lg:top-6 lg:h-[36rem]"
        />
        <ul aria-label="Список клиник" className="flex flex-col gap-3">
          {clinics.map((clinic) => (
            <li key={clinic.id}>
              <ClinicListCard clinic={clinic} selected={clinic.id === selectedId} onShow={() => setSelectedId(clinic.id)} />
            </li>
          ))}
        </ul>
      </div>
    )
  }

  return (
    <>
      <PageHeader eyebrow="Ветеринар" title="Клиники" description="Клиники на карте и списком: выберите, куда записаться." />
      {content()}
    </>
  )
}
