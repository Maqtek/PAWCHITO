from fastapi import APIRouter, HTTPException, status
from fastapi.exceptions import RequestValidationError

from app.routers.deps import AppointmentServiceDep, BookingNow, OwnerUser
from app.schemas.appointment import AppointmentCreate, AppointmentOut
from app.schemas.errors import error_responses
from app.services.appointments import (
    AppointmentConflictError,
    AppointmentFieldError,
    AppointmentNotFoundError,
)

router = APIRouter(prefix="/appointments", tags=["appointments"])


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")


@router.post("", status_code=status.HTTP_201_CREATED, responses=error_responses(401, 403, 409))
def create_appointment(
    data: AppointmentCreate,
    owner: OwnerUser,
    now: BookingNow,
    service: AppointmentServiceDep,
) -> AppointmentOut:
    try:
        row = service.create(owner.id, data, now)
        return AppointmentOut.model_validate(row, from_attributes=True)
    except AppointmentFieldError as exc:
        raise RequestValidationError(
            [
                {
                    "type": "appointment_invalid",
                    "loc": ("body", exc.field),
                    "msg": str(exc),
                }
            ]
        ) from None
    except AppointmentConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("/{id}", responses=error_responses(401, 403, 404))
def get_appointment(id: int, owner: OwnerUser, service: AppointmentServiceDep) -> AppointmentOut:
    try:
        row = service.get_owned(id, owner.id)
        return AppointmentOut.model_validate(row, from_attributes=True)
    except AppointmentNotFoundError:
        raise _not_found() from None


@router.post("/{id}/cancel", responses=error_responses(401, 403, 404, 409))
def cancel_appointment(
    id: int,
    owner: OwnerUser,
    now: BookingNow,
    service: AppointmentServiceDep,
) -> AppointmentOut:
    try:
        row = service.cancel(id, owner.id, now)
        return AppointmentOut.model_validate(row, from_attributes=True)
    except AppointmentNotFoundError:
        raise _not_found() from None
    except AppointmentConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
