from fastapi import APIRouter, HTTPException, status

from app.routers.deps import BookingNow, DbSession, OwnerUser
from app.schemas.errors import error_responses
from app.schemas.home import HomeSummary, PrescriptionProgress
from app.services.home import PrescriptionNotFoundError, get_home_summary, get_prescription_progress
from app.services.pets import PetNotFoundError

router = APIRouter()


@router.get("/home/summary", tags=["home"], responses=error_responses(401, 403, 404))
def home_summary(pet_id: int, owner: OwnerUser, db: DbSession, now: BookingNow) -> HomeSummary:
    try:
        return get_home_summary(db, owner.id, pet_id, now)
    except PetNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Питомец не найден") from None


@router.get(
    "/prescriptions/{id}/progress", tags=["prescriptions"], responses=error_responses(401, 403, 404)
)
def prescription_progress(id: int, owner: OwnerUser, db: DbSession) -> PrescriptionProgress:
    try:
        return get_prescription_progress(db, owner.id, id)
    except PrescriptionNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рецепт не найден") from None
