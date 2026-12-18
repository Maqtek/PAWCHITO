"""Клиника: часы работы, рабочие дни, аккаунт, скрытие (этап 3), точка на карте (Р-67)."""

from datetime import time
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Double, ForeignKey, SmallInteger
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import ArchivedMixin, Base, CreatedAtMixin, IdMixin

if TYPE_CHECKING:
    from app.models.user import User


class Clinic(IdMixin, ArchivedMixin, CreatedAtMixin, Base):
    """Клинику не удаляют, а скрывают (archived_at). Правила полей — Р-33, Р-34."""

    __tablename__ = "clinics"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="name_length"),
        CheckConstraint("char_length(address) BETWEEN 1 AND 200", name="address_length"),
        CheckConstraint("phone ~ '^\\+7[0-9]{10}$'", name="phone_format"),
        # часы в пределах одних суток, слоты по 30 минут: время только ЧЧ:00 или ЧЧ:30
        CheckConstraint("opens_at < closes_at", name="hours"),
        CheckConstraint(
            "date_part('minute', opens_at) IN (0, 30) AND date_part('second', opens_at) = 0 "
            "AND date_part('minute', closes_at) IN (0, 30) AND date_part('second', closes_at) = 0",
            name="half_hours",
        ),
        # 1 — понедельник … 7 — воскресенье, хотя бы один день
        CheckConstraint(
            "cardinality(work_days) BETWEEN 1 AND 7 AND work_days <@ '{1,2,3,4,5,6,7}'",
            name="work_days",
        ),
        # точка на карте: обе координаты или ни одной, градусы WGS 84 (Р-67)
        CheckConstraint(
            "(latitude IS NULL) = (longitude IS NULL) "
            "AND (latitude IS NULL OR latitude BETWEEN -90 AND 90) "
            "AND (longitude IS NULL OR longitude BETWEEN -180 AND 180)",
            name="location",
        ),
    )

    name: Mapped[str]
    address: Mapped[str]
    phone: Mapped[str]  # +7XXXXXXXXXX, нормализует фронт
    opens_at: Mapped[time]
    closes_at: Mapped[time]
    work_days: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    # точку ставит администратор; NULL — клиники нет на карте, но она есть в списке и записи
    latitude: Mapped[float | None] = mapped_column(Double)
    longitude: Mapped[float | None] = mapped_column(Double)
    # аккаунт клиники; NULL — администратор ещё не создал. Один аккаунт на клинику
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), unique=True
    )

    account: Mapped["User | None"] = relationship(back_populates="clinic")

    def works_on(self, iso_weekday: int) -> bool:
        """Работает ли клиника в этот день недели (date.isoweekday())."""
        return iso_weekday in self.work_days

    @property
    def location(self) -> dict[str, float] | None:
        """Точка для API — одно поле Location, а не два числа (Р-67)."""
        if self.latitude is None or self.longitude is None:
            return None
        return {"lat": self.latitude, "lng": self.longitude}

    @location.setter
    def location(self, value: dict[str, float] | None) -> None:
        """None убирает точку; половину точки задать нельзя."""
        self.latitude = None if value is None else value["lat"]
        self.longitude = None if value is None else value["lng"]
