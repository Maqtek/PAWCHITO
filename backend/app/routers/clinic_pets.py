from fastapi import APIRouter, HTTPException, status

from app.routers.deps import ClinicId, ObservationPeriod, PetServiceDep
from app.schemas.clinic_pet import ClinicPetCard
from app.schemas.errors import error_responses
from app.schemas.observation import ObservationOut
from app.services.pets import PetNotFoundError

router = APIRouter(prefix="/clinic/pets", tags=["clinic-pets"])


@router.get("/{pet_id}", responses=error_responses(401, 403, 404))
def get_clinic_pet(pet_id: int, clinic_id: ClinicId, service: PetServiceDep) -> ClinicPetCard:
    try:
        return service.get_clinic_card(pet_id, clinic_id)
    except PetNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Питомец не найден") from None


@router.get("/{pet_id}/observations", responses=error_responses(401, 403, 404))
def list_clinic_pet_observations(
    pet_id: int, clinic_id: ClinicId, period: ObservationPeriod, service: PetServiceDep
) -> list[ObservationOut]:
    try:
        return service.list_clinic_observations(pet_id, clinic_id, *period)
    except PetNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Питомец не найден") from None
