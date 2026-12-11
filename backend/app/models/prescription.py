"""Рецепт из итога приёма (этап 9; БП §6.2, Р-56, Р-63).

По рецепту итог создаёт дела курса — по делу на каждое время каждого дня.
"""

import datetime as dt
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import CheckConstraint, ForeignKey, Integer, Time
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin

if TYPE_CHECKING:
    from app.models.appointment import Appointment


class Prescription(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "prescriptions"
    __table_args__ = (
        CheckConstraint("char_length(drug) BETWEEN 1 AND 100", name="drug_length"),
        CheckConstraint("char_length(dosage) BETWEEN 1 AND 100", name="dosage_length"),
        # от 1 до 6 приёмов в день; что времена разные — проверяет API (в CHECK нельзя подзапрос)
        CheckConstraint("cardinality(times) BETWEEN 1 AND 6", name="times"),
        CheckConstraint("duration_days BETWEEN 1 AND 90", name="duration_days"),
        # «от дня приёма до дня приёма + 30» проверяет API: это сравнение с другой таблицей
    )

    # записи не удаляют — рецепт остаётся в истории
    appointment_id: Mapped[int] = mapped_column(
        ForeignKey("appointments.id", ondelete="RESTRICT"), index=True
    )
    drug: Mapped[str]  # препарат: «Амоксициллин»
    dosage: Mapped[str]  # дозировка: «1 таблетка 250 мг»
    times: Mapped[list[dt.time]] = mapped_column(ARRAY(Time()))  # 09:00, 21:00
    duration_days: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[dt.date]

    appointment: Mapped["Appointment"] = relationship(back_populates="prescriptions")

    @property
    def end_date(self) -> dt.date:
        """Последний день курса: 7 дней с 15 октября — по 21 октября."""
        return self.start_date + dt.timedelta(days=self.duration_days - 1)

    @property
    def title(self) -> str:
        """Название дел курса: «препарат, дозировка» (Р-63)."""
        return f"{self.drug}, {self.dosage}"

    def is_active(self, today: dt.date) -> bool:
        """Курс активен, пока не прошёл его последний день (Р-63)."""
        return today <= self.end_date

    def dose_times(self, tz: ZoneInfo, after: dt.datetime) -> list[dt.datetime]:
        """Время каждой дозы курса, кроме уже прошедшего (БП §6.2): 09:00 и 21:00 на 7 дней — 14."""
        result = []
        for day in range(self.duration_days):
            date = self.start_date + dt.timedelta(days=day)
            for time in sorted(self.times):
                at = dt.datetime.combine(date, time, tzinfo=tz)
                if at > after:
                    result.append(at)
        return result
