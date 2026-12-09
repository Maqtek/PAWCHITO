from fastapi import APIRouter, HTTPException, status
from fastapi.exceptions import RequestValidationError

from app.repositories.vet import VetRepository
from app.routers.deps import BookingNow, BusyStarts, DbSession, OwnerUser
from app.schemas.dates import CalendarDate
from app.schemas.slot import SlotOut
from app.services.slots import BOOKING_WINDOW, free_slots

router = APIRouter(prefix="/clinics", tags=["appointments"])


@router.get("/{clinic_id}/vets/{vet_id}/slots")
def list_free_slots(
    clinic_id: int,
    vet_id: int,
    date: CalendarDate,
    _: OwnerUser,
    db: DbSession,
    now: BookingNow,
    busy_starts: BusyStarts,
) -> list[SlotOut]:
    today = now.date()
    if not today <= date <= today + BOOKING_WINDOW:
        raise RequestValidationError(
            [
                {
                    "type": "booking_date_range",
                    "loc": ("query", "date"),
                    "msg": "Дата — от сегодня до 30 дней вперёд включительно",
                }
            ]
        )

    vet = VetRepository(db).get_for_clinic(vet_id, clinic_id)
    if vet is None or not vet.is_bookable or vet.clinic.is_archived:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Врач не принимает записи")

    return free_slots(vet.clinic, date, now=now, busy_starts=busy_starts)
