"""Запросы к таблице prescriptions."""

from collections.abc import Sequence
from datetime import date

from sqlalchemy import select

from app.models.appointment import Appointment
from app.models.enums import AppointmentStatus
from app.models.pet import Pet
from app.models.prescription import Prescription
from app.repositories.base import BaseRepository


class PrescriptionRepository(BaseRepository[Prescription]):
    model = Prescription

    def get_owned(self, prescription_id: int, owner_id: int) -> Prescription | None:
        """Рецепт, только если питомец этого владельца (прогресс курса: иначе 404, Р-63)."""
        stmt = (
            select(Prescription)
            .join(Appointment, Appointment.id == Prescription.appointment_id)
            .join(Pet, Pet.id == Appointment.pet_id)
            .where(Prescription.id == prescription_id, Pet.owner_id == owner_id)
        )
        return self.session.scalars(stmt).one_or_none()

    def active_for_pet(self, pet_id: int, today: date) -> Sequence[Prescription]:
        stmt = (
            select(Prescription)
            .join(Prescription.appointment)
            .where(
                Appointment.pet_id == pet_id,
                Appointment.status == AppointmentStatus.completed,
                Prescription.start_date + Prescription.duration_days - 1 >= today,
            )
            .order_by(Prescription.start_date.desc(), Prescription.id.desc())
        )
        return self.session.scalars(stmt).all()
