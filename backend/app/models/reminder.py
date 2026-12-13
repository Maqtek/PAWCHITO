"""Дела: дела курса лечения и свои дела владельца (этап 10; БП §7, Р-59–Р-63).

Дела курса создаёт итог приёма (этап 9) — по делу на каждую дозу рецепта.
Свои дела владелец заводит сам, с повтором или без.
"""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin
from app.models.enums import (
    EventCategory,
    ReminderSource,
    ReminderStatus,
    event_category,
    reminder_source,
    reminder_status,
)

if TYPE_CHECKING:
    from app.models.pet import Pet


class Reminder(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        CheckConstraint(
            "char_length(title) BETWEEN 1 AND CASE WHEN source = 'prescription' "
            "THEN 202 ELSE 100 END",
            name="title_length",
        ),
        # дело курса ссылается на рецепт, своё дело — нет
        CheckConstraint("(source = 'prescription') = (prescription_id IS NOT NULL)", name="source"),
        # повтор — только у своих дел, от 1 до 365 дней (у дела курса повтора нет, Р-63)
        CheckConstraint(
            "repeat_interval_days IS NULL "
            "OR (source = 'custom' AND repeat_interval_days BETWEEN 1 AND 365)",
            name="repeat",
        ),
        CheckConstraint("series_id IS NULL OR source = 'custom'", name="series"),
        # «выполнено» и «пропущено» — с временем отметки, «запланировано» — без
        CheckConstraint("(status = 'pending') = (done_at IS NULL)", name="done"),
        # одна доза курса на одно время — без дублей при повторном сохранении итога
        UniqueConstraint("prescription_id", "due_at"),
        # список дел: по питомцу, по плановому времени
        Index("ix_reminders_pet_id_due_at", "pet_id", "due_at"),
        Index(
            "ix_reminders_series_id", "series_id", postgresql_where=text("series_id IS NOT NULL")
        ),
    )

    # питомцев не удаляют, но если удалят — дела уйдут вместе с ним
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"))
    source: Mapped[ReminderSource] = mapped_column(reminder_source)
    # рецепт курса (внешний ключ добавлен миграцией 0010 вместе с таблицей prescriptions)
    prescription_id: Mapped[int | None] = mapped_column(
        ForeignKey("prescriptions.id", ondelete="RESTRICT")
    )
    title: Mapped[str]
    category: Mapped[EventCategory] = mapped_column(
        event_category, server_default=EventCategory.routine.value
    )
    due_at: Mapped[datetime]  # плановое время
    status: Mapped[ReminderStatus] = mapped_column(
        reminder_status, server_default=ReminderStatus.pending.value
    )
    done_at: Mapped[datetime | None]  # когда отметили «выполнено» или «пропущено»
    repeat_interval_days: Mapped[int | None] = mapped_column(Integer)
    # id первого дела серии — у своего дела с повтором, иначе NULL (контракты, раздел 6)
    series_id: Mapped[int | None] = mapped_column(BigInteger)

    pet: Mapped["Pet"] = relationship()

    def is_overdue(self, now: datetime) -> bool:
        """«Просрочено» не хранится: запланировано, а время уже прошло."""
        return self.status is ReminderStatus.pending and self.due_at < now

    def next_in_series(self) -> "Reminder | None":
        """Следующее дело серии — от ПЛАНОВОЙ даты, а не от момента отметки (БП §7, Р-61).

        Только у своего дела с повтором; у разового дела и дела курса — None.
        Сохранить его в сессии — задача сервиса.
        """
        if self.repeat_interval_days is None:
            return None
        return Reminder(
            pet_id=self.pet_id,
            source=self.source,
            title=self.title,
            category=self.category,
            due_at=self.due_at + timedelta(days=self.repeat_interval_days),
            repeat_interval_days=self.repeat_interval_days,
            series_id=self.series_id if self.series_id is not None else self.id,
        )
