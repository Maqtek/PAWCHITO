from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import ReminderSource, ReminderStatus
from app.models.reminder import Reminder
from app.repositories.pet import PetRepository
from app.repositories.prescription import PrescriptionRepository
from app.repositories.reminder import ReminderRepository
from app.schemas.reminder import ReminderCreate, ReminderFilters, ReminderOut, ReminderUpdate


class ReminderNotFoundError(Exception):
    pass


class ReminderForbiddenError(Exception):
    pass


class ReminderConflictError(Exception):
    pass


class ReminderFieldError(Exception):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def reminder_out(row: Reminder, now: datetime) -> ReminderOut:
    return ReminderOut(
        id=row.id,
        pet_id=row.pet_id,
        source=row.source,
        prescription_id=row.prescription_id,
        title=row.title,
        category=row.category,
        due_at=row.due_at,
        status=row.status,
        is_overdue=row.is_overdue(now),
        done_at=row.done_at,
        repeat_interval_days=row.repeat_interval_days,
        series_id=row.series_id,
    )


class ReminderService:
    def __init__(self, db: Session) -> None:
        self.rows = ReminderRepository(db)
        self.pets = PetRepository(db)
        self.prescriptions = PrescriptionRepository(db)
        self.tz = ZoneInfo(settings.timezone)

    def list_for_owner(self, owner_id: int, filters: ReminderFilters) -> Sequence[Reminder]:
        if (
            filters.date_from is not None
            and filters.date_to is not None
            and filters.date_from > filters.date_to
        ):
            raise ReminderFieldError("date_to", "Конец периода не может быть раньше начала")
        if filters.pet_id is not None and self.pets.get_owned(filters.pet_id, owner_id) is None:
            raise ReminderFieldError("pet_id", "Питомец не найден")
        if (
            filters.prescription_id is not None
            and self.prescriptions.get_owned(filters.prescription_id, owner_id) is None
        ):
            raise ReminderFieldError("prescription_id", "Рецепт не найден")
        return self.rows.list_for_owner(
            owner_id,
            pet_id=filters.pet_id,
            date_from=filters.date_from,
            date_to=filters.date_to,
            status=filters.status,
            prescription_id=filters.prescription_id,
        )

    def _checked_due_at(self, due_at: datetime, now: datetime) -> datetime:
        message = "Время дела — от текущей минуты до 365 дней вперёд"
        try:
            local_due = due_at.astimezone(self.tz)
        except OverflowError:
            raise ReminderFieldError("due_at", message) from None
        local_now = now.astimezone(self.tz)
        if local_due < local_now.replace(
            second=0, microsecond=0
        ) or local_due.date() > local_now.date() + timedelta(days=365):
            raise ReminderFieldError("due_at", message)
        return local_due

    def create(self, owner_id: int, data: ReminderCreate, now: datetime) -> Reminder:
        pet = self.pets.get_owned(data.pet_id, owner_id, for_update=True)
        if pet is None or pet.is_archived:
            raise ReminderFieldError("pet_id", "Питомец не найден или в архиве")
        row = self.rows.create(
            pet_id=pet.id,
            source=ReminderSource.custom,
            title=data.title,
            due_at=self._checked_due_at(data.due_at, now),
            category=data.category,
            repeat_interval_days=data.repeat_interval_days,
        )
        if data.repeat_interval_days is not None:
            self.rows.update(row, series_id=row.id)
        return row

    def _lock_owned(self, reminder_id: int, owner_id: int) -> Reminder:
        row = self.rows.get_owned(reminder_id, owner_id, for_update=True)
        if row is None:
            raise ReminderNotFoundError
        return row

    def update(
        self, reminder_id: int, owner_id: int, data: ReminderUpdate, now: datetime
    ) -> Reminder:
        row = self._lock_owned(reminder_id, owner_id)
        if row.source == ReminderSource.prescription:
            raise ReminderForbiddenError("Дела курса не редактируются")
        if row.status != ReminderStatus.pending:
            raise ReminderConflictError("Отмеченное дело не редактируется")
        changes = data.model_dump(exclude_unset=True)
        if data.due_at is not None:
            changes["due_at"] = self._checked_due_at(data.due_at, now)
        if "repeat_interval_days" in changes:
            changes["series_id"] = (
                (row.series_id or row.id) if data.repeat_interval_days is not None else None
            )
        return self.rows.update(row, **changes) if changes else row

    def mark(
        self,
        reminder_id: int,
        owner_id: int,
        status: Literal[ReminderStatus.done, ReminderStatus.skipped],
        now: datetime,
    ) -> tuple[Reminder, Reminder | None]:
        # Архивирование берёт блокировку питомца до удаления запланированных дел.
        if not self.rows.lock_pet_for_owner(reminder_id, owner_id):
            raise ReminderNotFoundError
        row = self._lock_owned(reminder_id, owner_id)
        if row.status != ReminderStatus.pending:
            raise ReminderConflictError("Дело уже отмечено")
        if row.due_at.astimezone(self.tz).date() > now.astimezone(self.tz).date():
            raise ReminderConflictError("Дело ещё не наступило")
        return row, self.rows.mark(row, status, now.astimezone(self.tz))

    def delete(self, reminder_id: int, owner_id: int) -> None:
        row = self._lock_owned(reminder_id, owner_id)
        if row.source == ReminderSource.prescription:
            raise ReminderForbiddenError("Дела курса не удаляются")
        if row.status != ReminderStatus.pending:
            raise ReminderConflictError("Отмеченное дело не удаляется")
        self.rows.delete_future_in_series(row)
        self.rows.delete(row)
