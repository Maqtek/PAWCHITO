"""SQLAlchemy ORM-модели — таблицы БД.

Каждую модель импортируем здесь: так Alembic «видит» её в Base.metadata.
"""

from app.models.appointment import Appointment
from app.models.base import ArchivedMixin, Base, CreatedAtMixin, IdMixin
from app.models.clinic import Clinic
from app.models.enums import (
    AppointmentReason,
    AppointmentStatus,
    CancelledBy,
    CareStatus,
    ConditionKind,
    DataSource,
    EventCategory,
    Level,
    NotificationType,
    PetSex,
    PetSpecies,
    ReminderSource,
    ReminderStatus,
    UserRole,
)
from app.models.health import Observation, PetCondition, Vaccination
from app.models.notification import Notification
from app.models.pet import Pet
from app.models.prescription import Prescription
from app.models.refresh_token import RefreshToken
from app.models.reminder import Reminder
from app.models.user import User
from app.models.vet import Vet

__all__ = [
    "Appointment",
    "AppointmentReason",
    "AppointmentStatus",
    "ArchivedMixin",
    "Base",
    "CancelledBy",
    "CareStatus",
    "Clinic",
    "ConditionKind",
    "CreatedAtMixin",
    "DataSource",
    "EventCategory",
    "IdMixin",
    "Level",
    "Notification",
    "NotificationType",
    "Observation",
    "Pet",
    "PetCondition",
    "PetSex",
    "PetSpecies",
    "Prescription",
    "RefreshToken",
    "Reminder",
    "ReminderSource",
    "ReminderStatus",
    "User",
    "UserRole",
    "Vaccination",
    "Vet",
]
