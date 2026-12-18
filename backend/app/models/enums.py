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


class AppointmentReason(enum.StrEnum):
    """Причина обращения — справочник (БП §5)."""

    checkup = "checkup"
    vaccination = "vaccination"
    illness = "illness"
    follow_up = "follow_up"
    other = "other"


class AppointmentStatus(enum.StrEnum):
    """Заявка → Подтверждена → Завершена; из первых двух — Отменена (БП §5)."""

    requested = "requested"
    confirmed = "confirmed"
    completed = "completed"
    cancelled = "cancelled"


class CancelledBy(enum.StrEnum):
    """Кто отменил запись; system — при архивировании питомца (Р-51)."""

    owner = "owner"
    clinic = "clinic"
    system = "system"


class CareStatus(enum.StrEnum):
    """Статус ухода — клиника выбирает в каждом итоге приёма (БП §6.3)."""

    routine = "routine"
    attention = "attention"
    treatment = "treatment"
    recovery = "recovery"
    prevention = "prevention"


class NotificationType(enum.StrEnum):
    """Событие, о котором уведомление (БП §9). Кому — в комментарии."""

    appointment_requested = "appointment_requested"  # клинике: новая заявка
    appointment_cancelled_by_owner = "appointment_cancelled_by_owner"  # клинике
    appointment_cancelled_pet_archived = "appointment_cancelled_pet_archived"  # клинике
    appointment_confirmed = "appointment_confirmed"  # владельцу
    appointment_cancelled_by_clinic = "appointment_cancelled_by_clinic"  # владельцу
    appointment_cancelled_clinic_unavailable = (
        "appointment_cancelled_clinic_unavailable"  # владельцу
    )
    outcome_added = "outcome_added"  # владельцу: внесён итог приёма (этап 9)
    pet_updated_by_clinic = "pet_updated_by_clinic"  # владельцу (этап 9)
    appointment_rescheduled = "appointment_rescheduled"  # владельцу (расширенная версия)


# Причина обращения -> тип события в календаре (БП §5)
REASON_CATEGORY: dict[AppointmentReason, EventCategory] = {
    AppointmentReason.checkup: EventCategory.routine,
    AppointmentReason.vaccination: EventCategory.prevention,
    AppointmentReason.illness: EventCategory.treatment,
    AppointmentReason.follow_up: EventCategory.treatment,
    AppointmentReason.other: EventCategory.routine,
}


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
appointment_reason = pg_enum(AppointmentReason, "appointment_reason")
appointment_status = pg_enum(AppointmentStatus, "appointment_status")
cancelled_by = pg_enum(CancelledBy, "cancelled_by")
notification_type = pg_enum(NotificationType, "notification_type")
care_status = pg_enum(CareStatus, "care_status")
