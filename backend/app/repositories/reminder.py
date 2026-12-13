"""Запросы к таблице reminders."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

from sqlalchemy import CursorResult, delete, func, insert, select

from app.core.config import settings
from app.models.enums import EventCategory, ReminderSource, ReminderStatus
from app.models.pet import Pet
from app.models.reminder import Reminder
from app.repositories.base import BaseRepository


def _start_of_day(day: date) -> datetime:
    """Начало дня по Москве: фильтры дат в API — календарные дни по Москве (Р-60)."""
    return datetime.combine(day, time.min, tzinfo=ZoneInfo(settings.timezone))


class ReminderRepository(BaseRepository[Reminder]):
    model = Reminder

    def create_course_doses(
        self, pet_id: int, prescription_id: int, title: str, due_times: list[datetime]
    ) -> None:
        if due_times:
            self.session.execute(
                insert(Reminder),
                [
                    {
                        "pet_id": pet_id,
                        "source": ReminderSource.prescription,
                        "prescription_id": prescription_id,
                        "title": title,
                        "category": EventCategory.treatment,
                        "due_at": due_at,
                    }
                    for due_at in due_times
                ],
            )

    def list_for_owner(
        self,
        owner_id: int,
        *,
        pet_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        status: ReminderStatus | None = None,
        prescription_id: int | None = None,
    ) -> Sequence[Reminder]:
        """Дела питомцев владельца, в том числе архивных (Р-60).

        Фильтры необязательны и складываются через «и»; даты включительно, по Москве.
        Порядок — по плановому времени, в одно время — по id.
        """
        stmt = select(Reminder).join(Pet, Pet.id == Reminder.pet_id).where(Pet.owner_id == owner_id)
        if pet_id is not None:
            stmt = stmt.where(Reminder.pet_id == pet_id)
        if date_from is not None:
            stmt = stmt.where(Reminder.due_at >= _start_of_day(date_from))
        if date_to is not None and date_to < date.max:
            stmt = stmt.where(Reminder.due_at < _start_of_day(date_to + timedelta(days=1)))
        if status is not None:
            stmt = stmt.where(Reminder.status == status)
        if prescription_id is not None:
            stmt = stmt.where(Reminder.prescription_id == prescription_id)
        return self.session.scalars(stmt.order_by(Reminder.due_at, Reminder.id)).all()

    def lock_pet_for_owner(self, reminder_id: int, owner_id: int) -> bool:
        stmt = (
            select(Pet.id)
            .join(Reminder, Reminder.pet_id == Pet.id)
            .where(Reminder.id == reminder_id, Pet.owner_id == owner_id)
            .with_for_update(of=Pet)
        )
        return self.session.scalar(stmt) is not None

    def mark(self, row: Reminder, status: ReminderStatus, at: datetime) -> Reminder | None:
        row.status = status
        row.done_at = at
        next_row = row.next_in_series()
        if next_row is not None:
            self.session.add(next_row)
        self.session.flush()
        return next_row

    def get_owned(
        self, reminder_id: int, owner_id: int, *, for_update: bool = False
    ) -> Reminder | None:
        """Дело, только если его питомец этого владельца (иначе API отдаёт 404)."""
        stmt = (
            select(Reminder)
            .join(Pet, Pet.id == Reminder.pet_id)
            .where(Reminder.id == reminder_id, Pet.owner_id == owner_id)
        )
        if for_update:
            stmt = stmt.with_for_update(of=Reminder).execution_options(populate_existing=True)
        return self.session.scalars(stmt).one_or_none()

    def delete_future_in_series(self, row: Reminder) -> None:
        if row.series_id is not None:
            self.session.execute(
                delete(Reminder).where(
                    Reminder.pet_id == row.pet_id,
                    Reminder.series_id == row.series_id,
                    Reminder.status == ReminderStatus.pending,
                    Reminder.due_at > row.due_at,
                )
            )

    def delete_pending_for_pet(self, pet_id: int) -> int:
        """Архивирование питомца удаляет его запланированные дела — свои и курса (Р-02).

        Отмеченные остаются в истории. Возвращает число удалённых — deleted_reminders в ответе.
        """
        stmt = delete(Reminder).where(
            Reminder.pet_id == pet_id, Reminder.status == ReminderStatus.pending
        )
        result = cast(CursorResult[Any], self.session.execute(stmt))
        return result.rowcount

    def progress(self, prescription_id: int) -> dict[ReminderStatus, int]:
        """Прогресс курса: сколько дел в каждом статусе (просроченные — в pending, Р-63)."""
        counts = self.progress_by_prescription([prescription_id]).get(prescription_id, {})
        return {status: counts.get(status, 0) for status in ReminderStatus}

    def progress_by_prescription(
        self, prescription_ids: Sequence[int]
    ) -> dict[int, dict[ReminderStatus, int]]:
        if not prescription_ids:
            return {}
        stmt = (
            select(Reminder.prescription_id, Reminder.status, func.count())
            .where(Reminder.prescription_id.in_(prescription_ids))
            .group_by(Reminder.prescription_id, Reminder.status)
        )
        result: dict[int, dict[ReminderStatus, int]] = defaultdict(dict)
        for prescription_id, status, count in self.session.execute(stmt):
            if prescription_id is not None:
                result[prescription_id][status] = count
        return dict(result)
