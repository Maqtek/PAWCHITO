from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.appointment import Appointment
from app.models.enums import NotificationType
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


def notify_clinic(db: Session, row: Appointment, event: NotificationType) -> None:
    recipient = row.clinic.user_id
    if recipient is None:
        return
    local = row.slot_start.astimezone(ZoneInfo(settings.timezone))
    when = f"{local.day} {_MONTHS[local.month - 1]} в {local:%H:%M}"
    if event == NotificationType.appointment_cancelled_pet_archived:
        text = f"Запись отменена — питомец в архиве: {row.pet.name}, {when}"
    else:
        prefix = {
            NotificationType.appointment_requested: "Новая заявка",
            NotificationType.appointment_cancelled_by_owner: "Владелец отменил запись",
        }[event]
        surname, *names = row.vet.full_name.split()
        initials = "".join(f"{part[0]}." for name in names for part in name.split(".") if part)
        short_name = f"{surname} {initials}".rstrip()
        text = f"{prefix}: {row.pet.name}, {when}, врач {short_name}"
    day = local.date().isoformat()
    NotificationRepository(db).create(
        user_id=recipient,
        type=event,
        text=text,
        link=f"/clinic/appointments?date_from={day}&date_to={day}",
    )
