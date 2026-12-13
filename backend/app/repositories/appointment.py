"""Запросы к таблице appointments."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload, selectinload

from app.models.appointment import ACTIVE_STATUSES, Appointment
from app.models.enums import AppointmentStatus, CancelledBy
from app.models.pet import Pet
from app.models.vet import Vet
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

    def get_for_clinic_update(self, appointment_id: int, clinic_id: int) -> Appointment | None:
        stmt = (
            select(Appointment)
            .where(Appointment.id == appointment_id, Appointment.clinic_id == clinic_id)
            .with_for_update()
        )
        return self.session.scalars(stmt).one_or_none()

    def list_for_clinic(
        self,
        clinic_id: int,
        now: datetime,
        *,
        status: AppointmentStatus | None,
        starts_at: datetime | None,
        ends_before: datetime | None,
        vet_id: int | None,
        awaiting_outcome: bool,
        requires_decision: bool,
    ) -> Sequence[Appointment]:
        stmt = select(Appointment).where(Appointment.clinic_id == clinic_id)
        if status is not None:
            stmt = stmt.where(Appointment.status == status)
        if starts_at is not None:
            stmt = stmt.where(Appointment.slot_start >= starts_at)
        if ends_before is not None:
            stmt = stmt.where(Appointment.slot_start < ends_before)
        if vet_id is not None:
            stmt = stmt.where(Appointment.vet_id == vet_id)
        if awaiting_outcome:
            stmt = stmt.where(
                Appointment.status == AppointmentStatus.confirmed, Appointment.slot_start <= now
            )
        if requires_decision:
            stmt = stmt.join(Appointment.vet).where(
                Appointment.status.in_(ACTIVE_STATUSES),
                Appointment.slot_start > now,
                or_(Vet.on_vacation.is_(True), Vet.archived_at.is_not(None)),
            )
        return self.session.scalars(stmt.order_by(Appointment.slot_start, Appointment.id)).all()

    def list_for_pet(
        self,
        pet_id: int,
        status: AppointmentStatus | None = None,
        *,
        clinic_id: int | None = None,
    ) -> Sequence[Appointment]:
        """История приёмов питомца от поздних к ранним (Р-51, Р-54)."""
        stmt = select(Appointment).where(Appointment.pet_id == pet_id)
        if clinic_id is not None:
            stmt = stmt.where(Appointment.clinic_id == clinic_id).options(
                joinedload(Appointment.pet),
                joinedload(Appointment.clinic),
                joinedload(Appointment.vet),
                selectinload(Appointment.prescriptions),
            )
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
