from fastapi import APIRouter, HTTPException, status
from fastapi.exceptions import RequestValidationError

from app.routers.deps import AppointmentServiceDep, BookingNow, OwnerUser
from app.schemas.dates import CalendarDate
from app.schemas.errors import error_responses
from app.schemas.slot import SlotOut
from app.services.appointments import AppointmentFieldError, AppointmentNotFoundError

router = APIRouter(prefix="/clinics", tags=["appointments"])


@router.get("/{clinic_id}/vets/{vet_id}/slots", responses=error_responses(401, 403, 404))
def list_free_slots(
    clinic_id: int,
    vet_id: int,
    date: CalendarDate,
    _: OwnerUser,
    now: BookingNow,
    service: AppointmentServiceDep,
) -> list[SlotOut]:
    try:
        return service.available_slots(clinic_id, vet_id, date, now)
    except AppointmentFieldError as exc:
        raise RequestValidationError(
            [{"type": "booking_date_range", "loc": ("query", exc.field), "msg": str(exc)}]
        ) from None
    except AppointmentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
