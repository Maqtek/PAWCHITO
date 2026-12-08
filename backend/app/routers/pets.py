from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status

from app.core.config import settings
from app.models.pet import Pet
from app.repositories.pet import PetRepository
from app.routers.deps import DbSession, OwnerUser
from app.schemas.pet import PetArchived, PetCreate, PetOut, PetUpdate

router = APIRouter(prefix="/pets", tags=["pets"])


def _owned(pets: PetRepository, pet_id: int, owner_id: int, *, for_update: bool = False) -> Pet:
    pet = pets.get_owned(pet_id, owner_id, for_update=for_update)
    if pet is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Питомец не найден")
    return pet


@router.get("")
def list_pets(owner: OwnerUser, db: DbSession, archived: bool = False) -> list[PetOut]:
    pets = PetRepository(db)
    rows = pets.list_archived_for_owner(owner.id) if archived else pets.list_for_owner(owner.id)
    return [PetOut.model_validate(pet) for pet in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_pet(data: PetCreate, owner: OwnerUser, db: DbSession) -> PetOut:
    pet = PetRepository(db).create(owner_id=owner.id, **data.model_dump())
    return PetOut.model_validate(pet)


@router.get("/{pet_id}")
def get_pet(pet_id: int, owner: OwnerUser, db: DbSession) -> PetOut:
    return PetOut.model_validate(_owned(PetRepository(db), pet_id, owner.id))


@router.patch("/{pet_id}")
def update_pet(pet_id: int, data: PetUpdate, owner: OwnerUser, db: DbSession) -> PetOut:
    pets = PetRepository(db)
    pet = _owned(pets, pet_id, owner.id, for_update=True)
    return PetOut.model_validate(pets.update(pet, **data.model_dump(exclude_unset=True)))


@router.post("/{pet_id}/archive")
def archive_pet(pet_id: int, owner: OwnerUser, db: DbSession) -> PetArchived:
    pets = PetRepository(db)
    pet = _owned(pets, pet_id, owner.id, for_update=True)
    if not pet.is_archived:
        pets.update(pet, archived_at=datetime.now(ZoneInfo(settings.timezone)))
    # Записи и дела появятся на этапах 7 и 10.
    return PetArchived(
        pet=PetOut.model_validate(pet), cancelled_appointments=0, deleted_reminders=0
    )


@router.post("/{pet_id}/restore")
def restore_pet(pet_id: int, owner: OwnerUser, db: DbSession) -> PetOut:
    pets = PetRepository(db)
    pet = _owned(pets, pet_id, owner.id, for_update=True)
    if pet.is_archived:
        pets.update(pet, archived_at=None)
    return PetOut.model_validate(pet)
