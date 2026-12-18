"""Здоровье питомца: особенности, дневник, прививки (этап 6).

source — кто внёс запись. Запись клиники владелец не меняет (Р-47).
У прививки клиники есть appointment_id — приём, на котором её внесли (этап 9).
"""

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import ArchivedMixin, Base, CreatedAtMixin, IdMixin
from app.models.enums import (
    ConditionKind,
    DataSource,
    Level,
    condition_kind,
    data_source,
    level,
)

if TYPE_CHECKING:
    from app.models.pet import Pet


class PetCondition(IdMixin, ArchivedMixin, CreatedAtMixin, Base):
    """Особенность здоровья. Не удаляется, а архивируется (Р-44)."""

    __tablename__ = "pet_conditions"
    __table_args__ = (
        CheckConstraint("char_length(title) BETWEEN 1 AND 100", name="title_length"),
        # пустой комментарий API сохраняет как NULL
        CheckConstraint(
            "description IS NULL OR char_length(description) BETWEEN 1 AND 1000",
            name="description_length",
        ),
    )

    # питомцев не удаляют, но если удалят — записи уйдут вместе с ним
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    kind: Mapped[ConditionKind] = mapped_column(condition_kind)
    title: Mapped[str]
    description: Mapped[str | None]
    source: Mapped[DataSource] = mapped_column(data_source, server_default=DataSource.owner.value)

    pet: Mapped["Pet"] = relationship()


class Observation(IdMixin, CreatedAtMixin, Base):
    """Запись дневника. Не удаляется, ошибку исправляют правкой (Р-43, Р-45)."""

    __tablename__ = "observations"
    __table_args__ = (
        CheckConstraint("date >= '1900-01-01'", name="date"),
        CheckConstraint("weight BETWEEN 0.1 AND 200", name="weight"),
        CheckConstraint(
            "symptoms IS NULL OR char_length(symptoms) BETWEEN 1 AND 500", name="symptoms_length"
        ),
        CheckConstraint("note IS NULL OR char_length(note) BETWEEN 1 AND 1000", name="note_length"),
        # хотя бы одно поле, кроме даты
        CheckConstraint(
            "weight IS NOT NULL OR appetite IS NOT NULL OR energy IS NOT NULL "
            "OR symptoms IS NOT NULL OR note IS NOT NULL",
            name="not_empty",
        ),
        # список: от новых дат к старым, в один день — от последней добавленной
        Index("ix_observations_pet_id_date", "pet_id", text("date DESC"), text("id DESC")),
    )

    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"))
    date: Mapped[dt.date]
    weight: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))  # кг, два знака после запятой
    appetite: Mapped[Level | None] = mapped_column(level)
    energy: Mapped[Level | None] = mapped_column(level)
    symptoms: Mapped[str | None]
    note: Mapped[str | None]
    source: Mapped[DataSource] = mapped_column(data_source, server_default=DataSource.owner.value)

    pet: Mapped["Pet"] = relationship()


class Vaccination(IdMixin, CreatedAtMixin, Base):
    """Прививка: из ветпаспорта (владелец) или с приёма (клиника) (Р-46)."""

    __tablename__ = "vaccinations"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="name_length"),
        CheckConstraint("date >= '1900-01-01'", name="date"),
        # следующая — строго позже; может быть в прошлом: прививка просрочена
        CheckConstraint("next_date IS NULL OR next_date > date", name="next_date"),
        # приём указан только у прививки клиники; у прививок владельца — NULL
        CheckConstraint("appointment_id IS NULL OR source = 'clinic'", name="appointment"),
    )

    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    date: Mapped[dt.date]
    next_date: Mapped[dt.date | None]
    source: Mapped[DataSource] = mapped_column(data_source, server_default=DataSource.owner.value)
    appointment_id: Mapped[int | None] = mapped_column(
        ForeignKey("appointments.id", ondelete="RESTRICT"), index=True
    )

    pet: Mapped["Pet"] = relationship()
