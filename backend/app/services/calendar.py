from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import AppointmentReason
from app.repositories.calendar import CalendarRepository
from app.repositories.pet import PetRepository
from app.schemas.appointment import AppointmentVetRef
from app.schemas.calendar import (
    CalendarAppointmentEvent,
    CalendarEvent,
    CalendarOut,
    CalendarReminderEvent,
    CalendarVaccinationEvent,
)
from app.schemas.pet import ClinicRef
from app.services.pets import PetNotFoundError

_REASON_LABELS = {
    AppointmentReason.checkup: "Плановый осмотр",
    AppointmentReason.vaccination: "Вакцинация",
    AppointmentReason.illness: "Заболевание",
    AppointmentReason.follow_up: "Повторный приём",
    AppointmentReason.other: "Другое",
}


def get_calendar(db: Session, owner_id: int, pet_id: int, now: datetime) -> CalendarOut:
    if PetRepository(db).get_owned(pet_id, owner_id) is None:
        raise PetNotFoundError

    tz = ZoneInfo(settings.timezone)
    today = now.astimezone(tz).date()
    tomorrow = today + timedelta(days=1)
    result = CalendarOut(today=[], tomorrow=[], later=[])
    for row in CalendarRepository(db).events(pet_id, today):
        event: CalendarEvent
        match row.type:
            case "reminder":
                event = CalendarReminderEvent(
                    type="reminder",
                    id=row.id,
                    title=row.title,
                    category=row.category,
                    at=row.at.astimezone(tz),
                    status=row.reminder_status,
                    is_overdue=row.at < now,
                    source=row.source,
                    repeat_interval_days=row.repeat_interval_days,
                )
            case "appointment":
                event = CalendarAppointmentEvent(
                    type="appointment",
                    id=row.id,
                    title=_REASON_LABELS[AppointmentReason(row.title)],
                    category=row.category,
                    at=row.at.astimezone(tz),
                    status=row.appointment_status,
                    clinic=ClinicRef(id=row.clinic_id, name=row.clinic_name),
                    vet=AppointmentVetRef(id=row.vet_id, full_name=row.vet_name),
                )
            case "vaccination_due":
                event = CalendarVaccinationEvent(
                    type="vaccination_due",
                    id=row.id,
                    title=row.title,
                    category=row.category,
                    at=row.day,
                )
            case _:
                raise ValueError(f"Неизвестный тип события календаря: {row.type}")
        if row.day <= today:
            result.today.append(event)
        elif row.day == tomorrow:
            result.tomorrow.append(event)
        else:
            result.later.append(event)
    return result
