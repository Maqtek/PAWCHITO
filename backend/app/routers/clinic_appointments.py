from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.exceptions import RequestValidationError

from app.routers.deps import AppointmentServiceDep, BookingNow, ClinicId, OutcomeServiceDep
from app.schemas.appointment import (
    AppointmentOut,
    ClinicAppointmentCancel,
    ClinicAppointmentFilters,
)
from app.schemas.errors import error_responses as errors
from app.schemas.outcome import OutcomeCreate, OutcomeResult
from app.services.appointments import (
    AppointmentConflictError,
    AppointmentFieldError,
    AppointmentNotFoundError,
)
from app.services.outcome import OutcomeDatesError

router = APIRouter(prefix="/clinic/appointments", tags=["clinic-appointments"])


@router.get("", responses=errors(401, 403))
def list_clinic_appointments(
    clinic_id: ClinicId,
    filters: Annotated[ClinicAppointmentFilters, Query()],
    now: BookingNow,
    service: AppointmentServiceDep,
) -> list[AppointmentOut]:
    try:
        rows = service.list_for_clinic(clinic_id, filters, now)
    except AppointmentFieldError as exc:
        raise RequestValidationError(
            [{"type": "appointment_filter", "loc": ("query", exc.field), "msg": str(exc)}]
        ) from None
    return service.outputs(rows)


@router.post("/{id}/confirm", responses=errors(401, 403, 404, 409))
def confirm_clinic_appointment(
    id: int, clinic_id: ClinicId, now: BookingNow, service: AppointmentServiceDep
) -> AppointmentOut:
    try:
        row = service.confirm_for_clinic(id, clinic_id, now)
    except AppointmentNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена") from None
    except AppointmentConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return AppointmentOut.model_validate(row, from_attributes=True)


@router.post("/{id}/cancel", responses=errors(401, 403, 404, 409))
def cancel_clinic_appointment(
    id: int,
    data: ClinicAppointmentCancel,
    clinic_id: ClinicId,
    now: BookingNow,
    service: AppointmentServiceDep,
) -> AppointmentOut:
    try:
        row = service.cancel_for_clinic(id, clinic_id, data.comment, now)
    except AppointmentNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена") from None
    except AppointmentConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return AppointmentOut.model_validate(row, from_attributes=True)


@router.post("/{id}/outcome", responses=errors(401, 403, 404, 409))
def complete_clinic_appointment(
    id: int, data: OutcomeCreate, clinic_id: ClinicId, now: BookingNow, service: OutcomeServiceDep
) -> OutcomeResult:
    try:
        return service.complete(id, clinic_id, data, now)
    except AppointmentNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена") from None
    except AppointmentConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except OutcomeDatesError as exc:
        raise RequestValidationError(
            [{"type": "outcome_date", "loc": loc, "msg": message} for loc, message in exc.errors]
        ) from None
