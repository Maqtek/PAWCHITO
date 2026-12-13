from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.exceptions import RequestValidationError

from app.core.config import settings
from app.models.enums import AppointmentStatus, DataSource
from app.models.health import PetCondition, Vaccination
from app.models.pet import Pet
from app.repositories.health import (
    ObservationRepository,
    PetConditionRepository,
    VaccinationRepository,
)
from app.repositories.pet import PetRepository
from app.repositories.timeline import TIMELINE_LIMIT, TIMELINE_MAX_LIMIT
from app.routers.deps import (
    AppointmentServiceDep,
    BookingNow,
    DbSession,
    ObservationPeriod,
    OwnerUser,
    PetServiceDep,
)
from app.schemas.appointment import AppointmentOut
from app.schemas.condition import ConditionCreate, ConditionOut, ConditionUpdate
from app.schemas.dates import CalendarDate
from app.schemas.errors import error_responses
from app.schemas.observation import (
    EMPTY_MESSAGE,
    OBSERVATION_FIELDS,
    ObservationCreate,
    ObservationOut,
    ObservationUpdate,
)
from app.schemas.pet import PetArchived, PetCreate, PetOut, PetUpdate
from app.schemas.timeline import TimelineItem
from app.schemas.vaccination import VaccinationCreate, VaccinationOut, VaccinationUpdate
from app.services.appointments import AppointmentNotFoundError
from app.services.pets import PetNotFoundError
from app.services.timeline import get_pet_timeline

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
def archive_pet(
    pet_id: int, owner: OwnerUser, service: PetServiceDep, now: BookingNow
) -> PetArchived:
    try:
        pet, cancelled, deleted = service.archive(owner.id, pet_id, now)
    except PetNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Питомец не найден") from None
    return PetArchived(
        pet=PetOut.model_validate(pet), cancelled_appointments=cancelled, deleted_reminders=deleted
    )


@router.post("/{pet_id}/restore")
def restore_pet(pet_id: int, owner: OwnerUser, db: DbSession) -> PetOut:
    pets = PetRepository(db)
    pet = _owned(pets, pet_id, owner.id, for_update=True)
    if pet.is_archived:
        pets.update(pet, archived_at=None)
    return PetOut.model_validate(pet)


def _editable_condition(
    conditions: PetConditionRepository, condition_id: int, pet_id: int
) -> PetCondition:
    condition = conditions.get_for_pet(condition_id, pet_id, for_update=True)
    if condition is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    if condition.source == DataSource.clinic:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Запись внесена клиникой — изменить её может только клиника",
        )
    return condition


@router.get("/{pet_id}/conditions")
def list_conditions(pet_id: int, owner: OwnerUser, db: DbSession) -> list[ConditionOut]:
    _owned(PetRepository(db), pet_id, owner.id)
    conditions = PetConditionRepository(db).list_active_for_pet(pet_id)
    return [ConditionOut.model_validate(condition) for condition in conditions]


@router.post("/{pet_id}/conditions", status_code=status.HTTP_201_CREATED)
def create_condition(
    pet_id: int, data: ConditionCreate, owner: OwnerUser, db: DbSession
) -> ConditionOut:
    _owned(PetRepository(db), pet_id, owner.id)
    condition = PetConditionRepository(db).create(
        pet_id=pet_id,
        source=DataSource.owner,
        **data.model_dump(),
    )
    return ConditionOut.model_validate(condition)


@router.patch("/{pet_id}/conditions/{id}")
def update_condition(
    pet_id: int, id: int, data: ConditionUpdate, owner: OwnerUser, db: DbSession
) -> ConditionOut:
    _owned(PetRepository(db), pet_id, owner.id)
    conditions = PetConditionRepository(db)
    condition = _editable_condition(conditions, id, pet_id)
    conditions.update(condition, **data.model_dump(exclude_unset=True))
    return ConditionOut.model_validate(condition)


@router.post("/{pet_id}/conditions/{id}/archive")
def archive_condition(pet_id: int, id: int, owner: OwnerUser, db: DbSession) -> ConditionOut:
    _owned(PetRepository(db), pet_id, owner.id)
    conditions = PetConditionRepository(db)
    condition = _editable_condition(conditions, id, pet_id)
    if not condition.is_archived:
        conditions.update(condition, archived_at=datetime.now(ZoneInfo(settings.timezone)))
    return ConditionOut.model_validate(condition)


@router.get("/{pet_id}/observations")
def list_observations(
    pet_id: int,
    owner: OwnerUser,
    db: DbSession,
    period: ObservationPeriod,
) -> list[ObservationOut]:
    _owned(PetRepository(db), pet_id, owner.id)
    rows = ObservationRepository(db).list_for_pet(pet_id, *period)
    return [ObservationOut.model_validate(row) for row in rows]


@router.post("/{pet_id}/observations", status_code=status.HTTP_201_CREATED)
def create_observation(
    pet_id: int, data: ObservationCreate, owner: OwnerUser, db: DbSession
) -> ObservationOut:
    _owned(PetRepository(db), pet_id, owner.id)
    row = ObservationRepository(db).create(
        pet_id=pet_id, source=DataSource.owner, **data.model_dump()
    )
    return ObservationOut.model_validate(row)


@router.patch("/{pet_id}/observations/{id}")
def update_observation(
    pet_id: int, id: int, data: ObservationUpdate, owner: OwnerUser, db: DbSession
) -> ObservationOut:
    _owned(PetRepository(db), pet_id, owner.id)
    observations = ObservationRepository(db)
    row = observations.get_for_pet(id, pet_id, for_update=True)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    if row.source == DataSource.clinic:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Запись внесена клиникой — изменить её может только клиника"
        )
    changes = data.model_dump(exclude_unset=True)
    if all(changes.get(field, getattr(row, field)) is None for field in OBSERVATION_FIELDS):
        raise RequestValidationError(
            [
                {
                    "type": "empty_observation",
                    "loc": ("body",),
                    "msg": EMPTY_MESSAGE,
                }
            ]
        )
    return ObservationOut.model_validate(observations.update(row, **changes))


def _check_next_date(given: date, following: date | None) -> None:
    if following is not None and following <= given:
        raise RequestValidationError(
            [
                {
                    "type": "next_date_order",
                    "loc": ("body", "next_date"),
                    "msg": "Следующая прививка — позже даты прививки",
                }
            ]
        )


def _editable_vaccination(
    vaccinations: VaccinationRepository, pet_id: int, vaccination_id: int
) -> Vaccination:
    row = vaccinations.get_for_pet(vaccination_id, pet_id, for_update=True)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    if row.source == DataSource.clinic:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Запись внесена клиникой — изменить её может только клиника"
        )
    return row


@router.get("/{pet_id}/vaccinations")
def list_vaccinations(pet_id: int, owner: OwnerUser, db: DbSession) -> list[VaccinationOut]:
    _owned(PetRepository(db), pet_id, owner.id)
    rows = VaccinationRepository(db).list_for_pet(pet_id)
    return [VaccinationOut.model_validate(row) for row in rows]


@router.post("/{pet_id}/vaccinations", status_code=status.HTTP_201_CREATED)
def create_vaccination(
    pet_id: int, data: VaccinationCreate, owner: OwnerUser, db: DbSession
) -> VaccinationOut:
    _check_next_date(data.date, data.next_date)
    _owned(PetRepository(db), pet_id, owner.id)
    row = VaccinationRepository(db).create(
        pet_id=pet_id, source=DataSource.owner, **data.model_dump()
    )
    return VaccinationOut.model_validate(row)


@router.patch("/{pet_id}/vaccinations/{id}")
def update_vaccination(
    pet_id: int, id: int, data: VaccinationUpdate, owner: OwnerUser, db: DbSession
) -> VaccinationOut:
    _owned(PetRepository(db), pet_id, owner.id)
    vaccinations = VaccinationRepository(db)
    row = _editable_vaccination(vaccinations, pet_id, id)
    changes = data.model_dump(exclude_unset=True)
    _check_next_date(changes.get("date", row.date), changes.get("next_date", row.next_date))
    return VaccinationOut.model_validate(vaccinations.update(row, **changes))


@router.delete("/{pet_id}/vaccinations/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vaccination(pet_id: int, id: int, owner: OwnerUser, db: DbSession) -> Response:
    _owned(PetRepository(db), pet_id, owner.id)
    vaccinations = VaccinationRepository(db)
    row = _editable_vaccination(vaccinations, pet_id, id)
    vaccinations.delete(row)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{pet_id}/appointments", responses=error_responses(401, 403, 404))
def list_pet_appointments(
    pet_id: int,
    owner: OwnerUser,
    service: AppointmentServiceDep,
    status: AppointmentStatus | None = None,
) -> list[AppointmentOut]:
    try:
        rows = service.list_for_pet(pet_id, owner.id, status)
    except AppointmentNotFoundError:
        raise HTTPException(404, "Питомец не найден") from None
    return service.outputs(rows)


@router.get("/{pet_id}/timeline", responses=error_responses(401, 403, 404))
def list_pet_timeline(
    pet_id: int,
    owner: OwnerUser,
    db: DbSession,
    before: CalendarDate | None = None,
    limit: Annotated[int, Query(ge=1, le=TIMELINE_MAX_LIMIT)] = TIMELINE_LIMIT,
) -> list[TimelineItem]:
    try:
        return get_pet_timeline(db, owner.id, pet_id, before, limit)
    except PetNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Питомец не найден") from None
