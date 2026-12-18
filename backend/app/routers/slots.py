from fastapi import APIRouter, HTTPException, status
from fastapi.exceptions import RequestValidationError

from app.repositories.clinic import ClinicRepository
from app.routers.deps import (
    AppointmentServiceDep,
    BookingNow,
    ClinicServiceDep,
    DbSession,
    OwnerUser,
)
from app.schemas.clinic import ClinicOut
from app.schemas.dates import CalendarDate
from app.schemas.errors import error_responses
from app.schemas.slot import SlotOut
from app.schemas.vet import VetOut
from app.services.appointments import AppointmentFieldError, AppointmentNotFoundError
from app.services.clinics import ClinicNotFoundError

router = APIRouter(prefix="/clinics", tags=["appointments"])


@router.get("", responses=error_responses(401, 403))
def list_booking_clinics(_: OwnerUser, db: DbSession) -> list[ClinicOut]:
    return [ClinicOut.model_validate(clinic) for clinic in ClinicRepository(db).list_active()]


@router.get("/{clinic_id}", responses=error_responses(401, 403, 404))
def get_booking_clinic(clinic_id: int, _: OwnerUser, service: ClinicServiceDep) -> ClinicOut:
    try:
        clinic = service.get_active(clinic_id)
    except ClinicNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Клиника не найдена") from None
    return ClinicOut.model_validate(clinic)


@router.get("/{clinic_id}/vets", responses=error_responses(401, 403, 404))
def list_booking_vets(
    clinic_id: int,
    _: OwnerUser,
    service: ClinicServiceDep,
    include_on_vacation: bool = False,
) -> list[VetOut]:
    try:
        vets = service.list_vets_for_owner(clinic_id, include_on_vacation=include_on_vacation)
    except ClinicNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Клиника не найдена") from None
    return [VetOut.model_validate(vet) for vet in vets]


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
