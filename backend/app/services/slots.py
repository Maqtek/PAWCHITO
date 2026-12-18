from collections.abc import Set
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.models.appointment import SLOT
from app.models.clinic import Clinic
from app.schemas.slot import SlotOut

SLOT_DURATION = SLOT
BOOKING_WINDOW = timedelta(days=30)


def free_slots(
    clinic: Clinic,
    day: date,
    *,
    now: datetime,
    busy_starts: Set[datetime],
) -> list[SlotOut]:
    """Свободные слоты доступного для записи врача за один день."""
    timezone = ZoneInfo(settings.timezone)
    today = now.astimezone(timezone).date()

    if not today <= day <= today + BOOKING_WINDOW:
        raise ValueError("Дата должна быть в пределах ближайших 30 дней")

    if not clinic.works_on(day.isoweekday()):
        return []

    start = datetime.combine(day, clinic.opens_at, tzinfo=timezone)
    closing = datetime.combine(day, clinic.closes_at, tzinfo=timezone)
    slots = []

    while start + SLOT_DURATION <= closing:
        end = start + SLOT_DURATION
        if start > now and start not in busy_starts:
            slots.append(SlotOut(slot_start=start, slot_end=end))
        start = end

    return slots
