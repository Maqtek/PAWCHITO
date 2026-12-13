from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.appointment import Appointment
from app.models.enums import AppointmentStatus, CareStatus, NotificationType
from app.models.pet import Pet
from app.repositories.notification import NotificationRepository

_MONTHS = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)


def _format_slot(local: datetime) -> str:
    return f"{local.day} {_MONTHS[local.month - 1]} в {local:%H:%M}"


def _short_vet_name(full_name: str) -> str:
    surname, *names = full_name.split()
    initials = "".join(f"{part[0]}." for name in names for part in name.split(".") if part)
    return f"{surname} {initials}".rstrip()


def notify_clinic(db: Session, row: Appointment, event: NotificationType) -> None:
    recipient = row.clinic.user_id
    if recipient is None:
        return
    local = row.slot_start.astimezone(ZoneInfo(settings.timezone))
    when = _format_slot(local)
    if event == NotificationType.appointment_cancelled_pet_archived:
        text = f"Запись отменена — питомец в архиве: {row.pet.name}, {when}"
    else:
        prefix = {
            NotificationType.appointment_requested: "Новая заявка",
            NotificationType.appointment_cancelled_by_owner: "Владелец отменил запись",
        }[event]
        text = f"{prefix}: {row.pet.name}, {when}, врач {_short_vet_name(row.vet.full_name)}"
    day = local.date().isoformat()
    NotificationRepository(db).create(
        user_id=recipient,
        type=event,
        text=text,
        link=f"/clinic/appointments?date_from={day}&date_to={day}",
    )


def notify_owner(db: Session, row: Appointment) -> None:
    when = _format_slot(row.slot_start.astimezone(ZoneInfo(settings.timezone)))
    if row.status == AppointmentStatus.confirmed:
        event = NotificationType.appointment_confirmed
        text = (
            f"Клиника «{row.clinic.name}» подтвердила запись: {row.pet.name}, {when}, "
            f"врач {_short_vet_name(row.vet.full_name)}"
        )
    else:
        event = NotificationType.appointment_cancelled_by_clinic
        text = (
            f"Клиника «{row.clinic.name}» отменила запись: {row.pet.name}, {when}. "
            f"Комментарий: «{row.clinic_comment}»"
        )
    NotificationRepository(db).create(
        user_id=row.pet.owner_id, type=event, text=text, link=f"/appointments/{row.id}"
    )


def notify_owner_clinic_unavailable(db: Session, row: Appointment) -> None:
    when = _format_slot(row.slot_start.astimezone(ZoneInfo(settings.timezone)))
    NotificationRepository(db).create(
        user_id=row.pet.owner_id,
        type=NotificationType.appointment_cancelled_clinic_unavailable,
        text=f"Запись отменена — клиника «{row.clinic.name}» больше не принимает: "
        f"{row.pet.name}, {when}",
        link=f"/appointments/{row.id}",
    )


def notify_outcome(
    db: Session, row: Appointment, care_status: CareStatus, reminders: int, changes: list[str]
) -> None:
    labels = {
        CareStatus.routine: "в норме",
        CareStatus.attention: "требует внимания",
        CareStatus.treatment: "на лечении",
        CareStatus.recovery: "восстанавливается",
        CareStatus.prevention: "на профилактике",
    }
    text = f"Внесён итог приёма: {row.pet.name} — {labels[care_status]}"
    if reminders:
        text += f". Дел курса: {reminders}"
    notifications = NotificationRepository(db)
    notifications.create(
        user_id=row.pet.owner_id,
        type=NotificationType.outcome_added,
        text=text,
        link=f"/appointments/{row.id}",
    )
    notify_pet_updated(db, row.pet, row.clinic.name, changes)


def notify_pet_updated(db: Session, pet: Pet, clinic_name: str, changes: list[str]) -> None:
    if changes:
        NotificationRepository(db).create(
            user_id=pet.owner_id,
            type=NotificationType.pet_updated_by_clinic,
            text=f"Клиника «{clinic_name}» обновила данные питомца {pet.name}: "
            f"{', '.join(changes)}",
            link="/pets",
        )
