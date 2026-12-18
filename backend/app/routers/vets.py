from fastapi import APIRouter, HTTPException, status

from app.repositories.vet import VetRepository
from app.routers.deps import ClinicId, DbSession
from app.schemas.vet import VetCreate, VetOut, VetUpdate

router = APIRouter(prefix="/clinic/vets", tags=["clinic"])


@router.get("")
def list_vets(clinic_id: ClinicId, db: DbSession, include_archived: bool = False) -> list[VetOut]:
    vets = VetRepository(db).list_for_clinic(clinic_id, include_archived)
    return [VetOut.model_validate(vet) for vet in vets]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_vet(data: VetCreate, clinic_id: ClinicId, db: DbSession) -> VetOut:
    vet = VetRepository(db).create(clinic_id=clinic_id, **data.model_dump())
    return VetOut.model_validate(vet)


@router.patch("/{id}")
def update_vet(id: int, data: VetUpdate, clinic_id: ClinicId, db: DbSession) -> VetOut:
    vets = VetRepository(db)
    vet = vets.get_for_clinic(id, clinic_id)
    if vet is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Врач не найден")
    return VetOut.model_validate(vets.update(vet, **data.model_dump(exclude_unset=True)))


def _set_archived(id: int, clinic_id: int, db: DbSession, *, archived: bool) -> VetOut:
    vet = VetRepository(db).set_archived(id, clinic_id, archived=archived)
    if vet is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Врач не найден")
    return VetOut.model_validate(vet)


@router.post("/{id}/archive")
def archive_vet(id: int, clinic_id: ClinicId, db: DbSession) -> VetOut:
    return _set_archived(id, clinic_id, db, archived=True)


@router.post("/{id}/restore")
def restore_vet(id: int, clinic_id: ClinicId, db: DbSession) -> VetOut:
    return _set_archived(id, clinic_id, db, archived=False)
