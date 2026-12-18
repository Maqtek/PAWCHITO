from datetime import date, datetime
from typing import BinaryIO

from sqlalchemy.orm import Session

from app.models.enums import DataSource, NotificationType
from app.models.pet import Pet
from app.repositories.appointment import AppointmentRepository
from app.repositories.clinic import ClinicRepository
from app.repositories.health import (
    ObservationRepository,
    PetConditionRepository,
    VaccinationRepository,
)
from app.repositories.pet import PetRepository
from app.repositories.reminder import ReminderRepository
from app.schemas.clinic_pet import ClinicPetCard, ClinicPetUpdate, PetPhoto, WeightCreate
from app.schemas.condition import ConditionCreate, ConditionOut
from app.schemas.observation import ObservationOut
from app.schemas.pet import PetOut
from app.schemas.vaccination import VaccinationOut
from app.services.appointment_views import appointment_outputs
from app.services.booking_notifications import notify_clinic, notify_pet_updated
from app.services.pet_photos import store_pet_photo


class PetNotFoundError(Exception):
    pass


class ClinicPetEditForbiddenError(Exception):
    pass


class PetService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.pets = PetRepository(db)

    def archive(self, owner_id: int, pet_id: int, now: datetime) -> tuple[Pet, int, int]:
        pet = self.pets.get_owned(pet_id, owner_id, for_update=True)
        if pet is None:
            raise PetNotFoundError
        if pet.is_archived:
            return pet, 0, 0
        self.pets.update(pet, archived_at=now)
        cancelled = AppointmentRepository(self.db).cancel_active_for_pet(pet.id, now)
        for row in cancelled:
            notify_clinic(self.db, row, NotificationType.appointment_cancelled_pet_archived)
        deleted = ReminderRepository(self.db).delete_pending_for_pet(pet.id)
        return pet, len(cancelled), deleted

    def _get_for_clinic(self, pet_id: int, clinic_id: int) -> Pet:
        pet = self.pets.get_for_clinic(pet_id, clinic_id)
        if pet is None:
            raise PetNotFoundError
        return pet

    def _get_editable_by_clinic(self, pet_id: int, clinic_id: int) -> Pet:
        pet = self.pets.get_for_clinic(pet_id, clinic_id, for_update=True)
        if pet is None:
            raise PetNotFoundError
        if not AppointmentRepository(self.db).has_completed(pet_id, clinic_id):
            raise ClinicPetEditForbiddenError
        return pet

    def _notify_clinic_update(self, pet: Pet, clinic_id: int, changes: list[str]) -> None:
        if changes:
            clinic = ClinicRepository(self.db).get(clinic_id)
            assert clinic is not None  # Завершённый приём ссылается на существующую клинику.
            notify_pet_updated(self.db, pet, clinic.name, changes)

    def update_for_clinic(self, pet_id: int, clinic_id: int, data: ClinicPetUpdate) -> PetOut:
        pet = self._get_editable_by_clinic(pet_id, clinic_id)
        changes = apply_clinic_pet_update(pet, data)
        self._notify_clinic_update(pet, clinic_id, changes)
        return PetOut.model_validate(pet)

    def record_weight_for_clinic(
        self, pet_id: int, clinic_id: int, data: WeightCreate
    ) -> ObservationOut:
        pet = self._get_editable_by_clinic(pet_id, clinic_id)
        row = ObservationRepository(self.db).create(
            pet_id=pet.id, date=data.date, weight=data.weight, source=DataSource.clinic
        )
        self._notify_clinic_update(pet, clinic_id, ["вес"])
        return ObservationOut.model_validate(row)

    def add_condition_for_clinic(
        self, pet_id: int, clinic_id: int, data: ConditionCreate
    ) -> ConditionOut:
        pet = self._get_editable_by_clinic(pet_id, clinic_id)
        row = PetConditionRepository(self.db).create(
            pet_id=pet.id, source=DataSource.clinic, **data.model_dump()
        )
        self._notify_clinic_update(pet, clinic_id, ["особенности здоровья"])
        return ConditionOut.model_validate(row)

    def update_photo_for_clinic(self, pet_id: int, clinic_id: int, file: BinaryIO) -> PetPhoto:
        pet = self._get_editable_by_clinic(pet_id, clinic_id)
        filename = store_pet_photo(self.db, pet.photo_file, file)
        self.pets.update(pet, photo_file=filename)
        self._notify_clinic_update(pet, clinic_id, ["фото"])
        return PetPhoto(photo_url=f"/media/{filename}")

    def get_clinic_card(self, pet_id: int, clinic_id: int) -> ClinicPetCard:
        pet = self._get_for_clinic(pet_id, clinic_id)
        conditions = PetConditionRepository(self.db).list_active_for_pet(pet_id)
        vaccinations = [
            VaccinationOut.model_validate(row)
            for row in VaccinationRepository(self.db).list_for_pet(pet_id)
        ]
        appointments = AppointmentRepository(self.db).list_for_pet(pet_id, clinic_id=clinic_id)
        return ClinicPetCard(
            pet=PetOut.model_validate(pet),
            conditions=[ConditionOut.model_validate(row) for row in conditions],
            vaccinations=vaccinations,
            appointments=appointment_outputs(self.db, appointments),
        )

    def list_clinic_observations(
        self, pet_id: int, clinic_id: int, date_from: date | None, date_to: date | None
    ) -> list[ObservationOut]:
        self._get_for_clinic(pet_id, clinic_id)
        rows = ObservationRepository(self.db).list_for_pet(pet_id, date_from, date_to)
        return [ObservationOut.model_validate(row) for row in rows]


def apply_clinic_pet_update(pet: Pet, data: ClinicPetUpdate) -> list[str]:
    submitted = data.model_dump(exclude_unset=True)
    changes = []
    for field, label in (("breed", "порода"), ("birth_date", "дата рождения"), ("sex", "пол")):
        if field in submitted and getattr(pet, field) != submitted[field]:
            setattr(pet, field, submitted[field])
            changes.append(label)
    return changes
