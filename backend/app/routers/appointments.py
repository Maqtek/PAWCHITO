from fastapi import APIRouter, HTTPException, status
from fastapi.exceptions import RequestValidationError

from app.routers.deps import AppointmentServiceDep, BookingNow, OwnerUser
from app.schemas.appointment import AppointmentCreate, AppointmentOut
from app.services.appointments import (
    AppointmentConflictError,
    AppointmentFieldError,
    AppointmentNotFoundError,
)

router = APIRouter(prefix="/appointments", tags=["appointments"])


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")


@router.post("", status_code=status.HTTP_201_CREATED)
def create_appointment(
    data: AppointmentCreate,
    owner: OwnerUser,
    now: BookingNow,
    service: AppointmentServiceDep,
) -> AppointmentOut:
    try:
        return service.create(owner.id, data, now)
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


@router.get("/{id}")
def get_appointment(id: int, owner: OwnerUser, service: AppointmentServiceDep) -> AppointmentOut:
    try:
        return service.get_owned(id, owner.id)
    except AppointmentNotFoundError:
        raise _not_found() from None


@router.post("/{id}/cancel")
def cancel_appointment(
    id: int,
    owner: OwnerUser,
    now: BookingNow,
    service: AppointmentServiceDep,
) -> AppointmentOut:
    try:
        return service.cancel(id, owner.id, now)
    except AppointmentNotFoundError:
        raise _not_found() from None
    except AppointmentConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
