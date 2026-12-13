from datetime import datetime

from sqlalchemy.orm import Session

from app.models.enums import NotificationType
from app.models.pet import Pet
from app.repositories.appointment import AppointmentRepository
from app.repositories.pet import PetRepository
from app.repositories.reminder import ReminderRepository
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
