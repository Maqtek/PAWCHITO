from fastapi import APIRouter, HTTPException, status

from app.routers.deps import BookingNow, DbSession, OwnerUser
from app.schemas.calendar import CalendarOut
from app.schemas.errors import error_responses
from app.services.calendar import get_calendar
from app.services.pets import PetNotFoundError

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("", responses=error_responses(401, 403, 404))
def calendar(pet_id: int, owner: OwnerUser, now: BookingNow, db: DbSession) -> CalendarOut:
    try:
        return get_calendar(db, owner.id, pet_id, now)
    except PetNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Питомец не найден") from None
