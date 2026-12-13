from datetime import date, datetime

from sqlalchemy.orm import Session

from app.models.enums import NotificationType
from app.models.pet import Pet
from app.repositories.appointment import AppointmentRepository
from app.repositories.health import (
    ObservationRepository,
    PetConditionRepository,
    VaccinationRepository,
)
from app.repositories.pet import PetRepository
from app.repositories.reminder import ReminderRepository
from app.schemas.clinic_pet import ClinicPetCard
from app.schemas.condition import ConditionOut
from app.schemas.observation import ObservationOut
from app.schemas.pet import PetOut
from app.schemas.vaccination import VaccinationOut
from app.services.appointment_views import appointment_outputs
from app.services.booking_notifications import notify_clinic


class PetNotFoundError(Exception):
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
