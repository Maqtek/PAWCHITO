from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.exceptions import RequestValidationError

from app.routers.deps import BookingNow, OwnerUser, ReminderServiceDep
from app.schemas.errors import error_responses as errors
from app.schemas.reminder import ReminderCreate, ReminderFilters, ReminderOut, ReminderUpdate
from app.services.reminders import (
    ReminderConflictError,
    ReminderFieldError,
    ReminderForbiddenError,
    ReminderNotFoundError,
    reminder_out,
)

router = APIRouter(prefix="/reminders", tags=["reminders"])


@contextmanager
def _reminder_errors(location: Literal["query", "body"] = "body") -> Iterator[None]:
    try:
        yield
    except ReminderFieldError as exc:
        raise RequestValidationError(
            [{"type": "reminder_invalid", "loc": (location, exc.field), "msg": str(exc)}]
        ) from None
    except ReminderNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Дело не найдено") from None
    except ReminderForbiddenError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from None
    except ReminderConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("", responses=errors(401, 403))
def list_reminders(
    owner: OwnerUser,
    filters: Annotated[ReminderFilters, Query()],
    now: BookingNow,
    service: ReminderServiceDep,
) -> list[ReminderOut]:
    with _reminder_errors("query"):
        return [reminder_out(row, now) for row in service.list_for_owner(owner.id, filters)]


@router.post("", status_code=status.HTTP_201_CREATED, responses=errors(401, 403))
def create_reminder(
    data: ReminderCreate, owner: OwnerUser, now: BookingNow, service: ReminderServiceDep
) -> ReminderOut:
    with _reminder_errors():
        return reminder_out(service.create(owner.id, data, now), now)


@router.patch("/{id}", responses=errors(401, 403, 404, 409))
def update_reminder(
    id: int, data: ReminderUpdate, owner: OwnerUser, now: BookingNow, service: ReminderServiceDep
) -> ReminderOut:
    with _reminder_errors():
        return reminder_out(service.update(id, owner.id, data, now), now)


@router.delete(
    "/{id}", status_code=status.HTTP_204_NO_CONTENT, responses=errors(401, 403, 404, 409)
)
def delete_reminder(id: int, owner: OwnerUser, service: ReminderServiceDep) -> None:
    with _reminder_errors():
        service.delete(id, owner.id)
