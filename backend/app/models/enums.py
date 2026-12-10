"""Перечисления. Каждое становится типом ENUM в PostgreSQL.

Значения — как в контрактах API и глоссарии.
"""

import enum

from sqlalchemy import Enum


class UserRole(enum.StrEnum):
    owner = "owner"
    clinic = "clinic"
    admin = "admin"


class PetSpecies(enum.StrEnum):
    dog = "dog"
    cat = "cat"
    other = "other"


class PetSex(enum.StrEnum):
    male = "male"
    female = "female"
    unknown = "unknown"


class ConditionKind(enum.StrEnum):
    """Особенность здоровья: аллергия или хроническое заболевание."""

    allergy = "allergy"
    chronic = "chronic"


class Level(enum.StrEnum):
    """Аппетит и энергия: снижен / норма / повышен."""

    low = "low"
    normal = "normal"
    high = "high"


class DataSource(enum.StrEnum):
    """Кто внёс запись о здоровье: владелец или клиника."""

    owner = "owner"
    clinic = "clinic"


class ReminderSource(enum.StrEnum):
    """Откуда дело: из курса лечения (рецепта) или своё дело владельца."""

    prescription = "prescription"
    custom = "custom"


class ReminderStatus(enum.StrEnum):
    """Запланировано / выполнено / пропущено. «Просрочено» не хранится, а вычисляется."""

    pending = "pending"
    done = "done"
    skipped = "skipped"


class EventCategory(enum.StrEnum):
    """Тип события: лечение / уход / профилактика (дела, позже — записи к врачу)."""

    treatment = "treatment"
    routine = "routine"
    prevention = "prevention"


def pg_enum(py_enum: type[enum.Enum], name: str) -> Enum:
    """Тип колонки: хранить в БД значения ("owner"), а не имена членов enum."""
    return Enum(py_enum, name=name, values_callable=lambda e: [m.value for m in e])


user_role = pg_enum(UserRole, "user_role")
pet_species = pg_enum(PetSpecies, "pet_species")
pet_sex = pg_enum(PetSex, "pet_sex")
condition_kind = pg_enum(ConditionKind, "condition_kind")
level = pg_enum(Level, "level")
data_source = pg_enum(DataSource, "data_source")
reminder_source = pg_enum(ReminderSource, "reminder_source")
reminder_status = pg_enum(ReminderStatus, "reminder_status")
event_category = pg_enum(EventCategory, "event_category")
