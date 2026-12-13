from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.appointment import Appointment
from app.models.enums import AppointmentStatus, CancelledBy, NotificationType
from app.repositories.appointment import AppointmentRepository
from app.repositories.pet import PetRepository
from app.repositories.vet import VetRepository
from app.schemas.appointment import AppointmentCreate, AppointmentOut, ClinicAppointmentFilters
from app.schemas.slot import SlotOut
from app.services.appointment_views import appointment_outputs
from app.services.booking_notifications import notify_clinic, notify_owner
from app.services.slots import BOOKING_WINDOW, free_slots


class AppointmentNotFoundError(Exception):
    pass


class AppointmentConflictError(Exception):
    pass


class AppointmentFieldError(Exception):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


class AppointmentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.rows = AppointmentRepository(db)
        self.pets = PetRepository(db)
        self.vets = VetRepository(db)
        self.tz = ZoneInfo(settings.timezone)

    def outputs(self, rows: Sequence[Appointment]) -> list[AppointmentOut]:
        return appointment_outputs(self.db, rows)

    def available_slots(
        self, clinic_id: int, vet_id: int, day: date, now: datetime
    ) -> list[SlotOut]:
        today = now.astimezone(self.tz).date()
        if not today <= day <= today + BOOKING_WINDOW:
            raise AppointmentFieldError("date", "Дата — от сегодня до 30 дней вперёд включительно")
        vet = self.vets.get_for_clinic(vet_id, clinic_id)
        if vet is None or not vet.is_bookable or vet.clinic.is_archived:
            raise AppointmentNotFoundError("Врач не принимает записи")
        midnight = datetime.combine(day, time.min, tzinfo=self.tz)
        busy = self.rows.busy_slots(vet_id, midnight, midnight + timedelta(days=1))
        return free_slots(vet.clinic, day, now=now, busy_starts=busy)

    def create(self, owner_id: int, data: AppointmentCreate, now: datetime) -> Appointment:
        pet = self.pets.get_owned(data.pet_id, owner_id, for_update=True)
        if pet is None or pet.is_archived:
            raise AppointmentFieldError("pet_id", "Питомец не найден или в архиве")
        vet = self.vets.get_for_booking(data.vet_id)
        if vet is None or not vet.is_bookable or vet.clinic.is_archived:
            raise AppointmentFieldError("vet_id", "Врач недоступен для записи")
        start = data.slot_start.astimezone(self.tz)
        try:
            grid = free_slots(vet.clinic, start.date(), now=now, busy_starts=set())
        except ValueError as exc:
            raise AppointmentFieldError("slot_start", str(exc)) from None
        if not any(slot.slot_start == start for slot in grid):
            raise AppointmentFieldError("slot_start", "Время вне расписания или уже наступило")
        try:
            row = self.rows.create(
                pet_id=pet.id,
                vet_id=vet.id,
                clinic_id=vet.clinic_id,
                slot_start=start,
                reason=data.reason,
                reason_comment=data.reason_comment,
            )
        except IntegrityError as exc:
            diag = getattr(exc.orig, "diag", None)
            if getattr(diag, "constraint_name", None) == "uq_appointments_vet_slot":
                raise AppointmentConflictError("Слот уже занят") from None
            raise
        notify_clinic(self.db, row, NotificationType.appointment_requested)
        return row

    def get_owned(self, appointment_id: int, owner_id: int) -> Appointment:
        row = self.rows.get_owned(appointment_id, owner_id)
        if row is None:
            raise AppointmentNotFoundError
        return row

    def list_for_pet(
        self, pet_id: int, owner_id: int, status: AppointmentStatus | None
    ) -> Sequence[Appointment]:
        if self.pets.get_owned(pet_id, owner_id) is None:
            raise AppointmentNotFoundError("Питомец не найден")
        return self.rows.list_for_pet(pet_id, status)

    def cancel(self, appointment_id: int, owner_id: int, now: datetime) -> Appointment:
        row = self.rows.get_owned(appointment_id, owner_id, for_update=True)
        if row is None:
            raise AppointmentNotFoundError
        if not row.is_active:
            raise AppointmentConflictError("Запись уже завершена или отменена")
        if row.has_started(now):
            raise AppointmentConflictError("Приём уже начался")
        self.rows.update(
            row,
            status=AppointmentStatus.cancelled,
            cancelled_by=CancelledBy.owner,
            cancelled_at=now,
        )
        notify_clinic(self.db, row, NotificationType.appointment_cancelled_by_owner)
        return row

    def list_for_clinic(
        self, clinic_id: int, filters: ClinicAppointmentFilters, now: datetime
    ) -> Sequence[Appointment]:
        first_day, last_day = filters.date_from, filters.date_to
        if first_day is not None and last_day is not None and first_day > last_day:
            raise AppointmentFieldError("date_to", "Конец периода не может быть раньше начала")
        vet_id = filters.vet_id
        if vet_id is not None and self.vets.get_for_clinic(vet_id, clinic_id) is None:
            raise AppointmentFieldError("vet_id", "Врач не найден в этой клинике")
        starts_at = (
            datetime.combine(first_day, time.min, tzinfo=self.tz) if first_day is not None else None
        )
        ends_before = (
            datetime.combine(last_day + timedelta(days=1), time.min, tzinfo=self.tz)
            if last_day is not None and last_day < date.max
            else None
        )
        return self.rows.list_for_clinic(
            clinic_id,
            now,
            status=filters.status,
            starts_at=starts_at,
            ends_before=ends_before,
            vet_id=vet_id,
            awaiting_outcome=filters.awaiting_outcome,
            requires_decision=filters.requires_decision,
        )

    def _lock_clinic_appointment(self, appointment_id: int, clinic_id: int) -> Appointment:
        row = self.rows.get_for_clinic_update(appointment_id, clinic_id)
        if row is None:
            raise AppointmentNotFoundError
        return row

    def confirm_for_clinic(self, appointment_id: int, clinic_id: int, now: datetime) -> Appointment:
        row = self._lock_clinic_appointment(appointment_id, clinic_id)
        if row.status != AppointmentStatus.requested:
            raise AppointmentConflictError("Подтвердить можно только заявку")
        if row.has_started(now):
            raise AppointmentConflictError("Приём уже начался")
        self.rows.update(row, status=AppointmentStatus.confirmed)
        notify_owner(self.db, row)
        return row

    def cancel_for_clinic(
        self, appointment_id: int, clinic_id: int, comment: str, now: datetime
    ) -> Appointment:
        row = self._lock_clinic_appointment(appointment_id, clinic_id)
        if not row.is_active:
            raise AppointmentConflictError("Запись уже завершена или отменена")
        self.rows.update(
            row,
            status=AppointmentStatus.cancelled,
            cancelled_by=CancelledBy.clinic,
            cancelled_at=now,
            clinic_comment=comment,
        )
        notify_owner(self.db, row)
        return row
