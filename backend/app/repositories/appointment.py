"""Запросы к таблице appointments."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select

from app.models.appointment import ACTIVE_STATUSES, Appointment
from app.models.enums import AppointmentStatus, CancelledBy
from app.models.pet import Pet
from app.repositories.base import BaseRepository


class AppointmentRepository(BaseRepository[Appointment]):
    model = Appointment

    def get_owned(
        self, appointment_id: int, owner_id: int, *, for_update: bool = False
    ) -> Appointment | None:
        """Запись, только если её питомец этого владельца (иначе API отдаёт 404)."""
        stmt = (
            select(Appointment)
            .join(Pet, Pet.id == Appointment.pet_id)
            .where(Appointment.id == appointment_id, Pet.owner_id == owner_id)
        )
        if for_update:
            stmt = stmt.with_for_update(of=Appointment)
        return self.session.scalars(stmt).one_or_none()

    def list_for_pet(
        self, pet_id: int, status: AppointmentStatus | None = None
    ) -> Sequence[Appointment]:
        """«Мои записи» питомца: от поздних к ранним (Р-51)."""
        stmt = select(Appointment).where(Appointment.pet_id == pet_id)
        if status is not None:
            stmt = stmt.where(Appointment.status == status)
        stmt = stmt.order_by(Appointment.slot_start.desc(), Appointment.id.desc())
        return self.session.scalars(stmt).all()

    def busy_slots(self, vet_id: int, start: datetime, end: datetime) -> set[datetime]:
        """Начала занятых слотов врача в [start, end) — чтобы показать свободные (Р-49)."""
        stmt = select(Appointment.slot_start).where(
            Appointment.vet_id == vet_id,
            Appointment.status.in_(ACTIVE_STATUSES),
            Appointment.slot_start >= start,
            Appointment.slot_start < end,
        )
        return set(self.session.scalars(stmt).all())

    def cancel_active_for_pet(self, pet_id: int, at: datetime) -> list[Appointment]:
        """Архивирование питомца отменяет его заявки и подтверждённые записи (Р-02, Р-51).

        Возвращает отменённые записи: по ним сервис уведомит клиники,
        их число — cancelled_appointments в ответе.
        """
        stmt = (
            select(Appointment)
            .where(
                Appointment.pet_id == pet_id,
                Appointment.status.in_(ACTIVE_STATUSES),
                Appointment.slot_start > at,
            )
            .with_for_update()
        )
        cancelled = list(self.session.scalars(stmt).all())
        for appointment in cancelled:
            appointment.status = AppointmentStatus.cancelled
            appointment.cancelled_by = CancelledBy.system
            appointment.cancelled_at = at
        self.session.flush()
        return cancelled

    def has_completed(self, pet_id: int, clinic_id: int) -> bool:
        """Есть ли завершённый приём питомца в этой клинике: без него карточку не меняют (Р-57)."""
        stmt = select(Appointment.id).where(
            Appointment.pet_id == pet_id,
            Appointment.clinic_id == clinic_id,
            Appointment.status == AppointmentStatus.completed,
        )
        return self.session.scalars(stmt.limit(1)).first() is not None
