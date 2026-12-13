from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.appointment import Appointment
from app.models.enums import AppointmentStatus, DataSource
from app.repositories.appointment import AppointmentRepository
from app.repositories.health import (
    ObservationRepository,
    PetConditionRepository,
    VaccinationRepository,
)
from app.repositories.pet import PetRepository
from app.repositories.prescription import PrescriptionRepository
from app.repositories.reminder import ReminderRepository
from app.schemas.outcome import OutcomeCreate, OutcomeResult
from app.services.appointment_views import appointment_outputs
from app.services.appointments import AppointmentConflictError, AppointmentNotFoundError
from app.services.booking_notifications import notify_outcome


class OutcomeDatesError(Exception):
    def __init__(self, errors: list[tuple[tuple[str, str, int, str], str]]) -> None:
        self.errors = errors


def _validate_dates(data: OutcomeCreate, visit_day: date, today: date) -> None:
    errors: list[tuple[tuple[str, str, int, str], str]] = []
    for index, prescription in enumerate(data.prescriptions):
        start = prescription.start_date
        if start is not None and not timedelta() <= start - visit_day <= timedelta(days=30):
            errors.append(
                (
                    ("body", "prescriptions", index, "start_date"),
                    "Дата начала — от дня приёма до 30 дней после",
                )
            )
    for index, vaccination in enumerate(data.vaccinations):
        if not visit_day <= vaccination.date <= today:
            errors.append(
                (
                    ("body", "vaccinations", index, "date"),
                    "Дата прививки — от дня приёма до сегодня",
                )
            )
        if vaccination.next_date is not None and vaccination.next_date <= vaccination.date:
            errors.append(
                (
                    ("body", "vaccinations", index, "next_date"),
                    "Следующая прививка — позже даты прививки",
                )
            )
    if errors:
        raise OutcomeDatesError(errors)


class OutcomeService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.appointments = AppointmentRepository(db)
        self.pets = PetRepository(db)
        self.tz = ZoneInfo(settings.timezone)

    def complete(
        self, appointment_id: int, clinic_id: int, data: OutcomeCreate, now: datetime
    ) -> OutcomeResult:
        # Тот же порядок блокировок, что при архивации питомца: питомец, затем запись.
        pet = self.pets.lock_for_clinic_appointment(appointment_id, clinic_id)
        if pet is None:
            raise AppointmentNotFoundError
        row = self.appointments.get_for_clinic_update(appointment_id, clinic_id)
        if row is None:
            raise AppointmentNotFoundError
        if row.status == AppointmentStatus.completed:
            raise AppointmentConflictError("Итог уже внесён")
        if row.status != AppointmentStatus.confirmed:
            raise AppointmentConflictError("Итог вносится только у подтверждённой записи")
        if not row.can_add_outcome(now):
            raise AppointmentConflictError("Время приёма ещё не наступило")

        visit_day = row.slot_start.astimezone(self.tz).date()
        _validate_dates(data, visit_day, now.astimezone(self.tz).date())
        reminders = self._create_prescriptions(row, visit_day, data, now)

        vaccinations = VaccinationRepository(self.db)
        for vaccine in data.vaccinations:
            vaccinations.create(
                pet_id=pet.id,
                appointment_id=row.id,
                source=DataSource.clinic,
                **vaccine.model_dump(),
            )

        conditions = PetConditionRepository(self.db)
        for condition in data.conditions:
            conditions.create(pet_id=pet.id, source=DataSource.clinic, **condition.model_dump())

        changes = []
        update = data.pet_update
        if update.weight is not None:
            ObservationRepository(self.db).create(
                pet_id=pet.id, date=visit_day, weight=update.weight, source=DataSource.clinic
            )
            changes.append("вес")
        labels = {"breed": "порода", "birth_date": "дата рождения", "sex": "пол"}
        for field, value in update.model_dump(exclude_unset=True, exclude={"weight"}).items():
            if getattr(pet, field) != value:
                setattr(pet, field, value)
                changes.append(labels[field])
        if data.conditions:
            changes.append("особенности здоровья")

        pet.set_care_status(data.care_status, clinic_id, now)
        self.appointments.update(
            row,
            status=AppointmentStatus.completed,
            completed_at=now,
            conclusion=data.conclusion,
            recommendations=data.recommendations or None,
            care_status=data.care_status,
        )
        notify_outcome(self.db, row, data.care_status, reminders, changes)
        return OutcomeResult(
            appointment=appointment_outputs(self.db, [row])[0], created_reminders=reminders
        )

    def _create_prescriptions(
        self, row: Appointment, visit_day: date, data: OutcomeCreate, now: datetime
    ) -> int:
        prescriptions = PrescriptionRepository(self.db)
        reminders = ReminderRepository(self.db)
        count = 0
        for item in data.prescriptions:
            rx = prescriptions.create(
                appointment=row,
                drug=item.drug,
                dosage=item.dosage,
                times=[time.fromisoformat(value) for value in item.times],
                duration_days=item.duration_days,
                start_date=item.start_date or visit_day,
            )
            due_times = rx.dose_times(self.tz, now)
            reminders.create_course_doses(row.pet_id, rx.id, rx.title, due_times)
            count += len(due_times)
        return count
