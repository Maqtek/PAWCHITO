from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import ReminderStatus
from app.repositories.appointment import AppointmentRepository
from app.repositories.pet import PetRepository
from app.repositories.prescription import PrescriptionRepository
from app.repositories.reminder import ReminderRepository
from app.schemas.appointment import AppointmentOut
from app.schemas.home import HomeCourse, HomeSummary, PrescriptionProgress
from app.schemas.pet import PetOut
from app.services.pets import PetNotFoundError
from app.services.reminders import reminder_out


class PrescriptionNotFoundError(Exception):
    pass


def get_prescription_progress(
    db: Session, owner_id: int, prescription_id: int
) -> PrescriptionProgress:
    if PrescriptionRepository(db).get_owned(prescription_id, owner_id) is None:
        raise PrescriptionNotFoundError
    counts = ReminderRepository(db).progress(prescription_id)
    return PrescriptionProgress(
        prescription_id=prescription_id,
        total=sum(counts.values()),
        done=counts[ReminderStatus.done],
        skipped=counts[ReminderStatus.skipped],
        pending=counts[ReminderStatus.pending],
    )


def get_home_summary(db: Session, owner_id: int, pet_id: int, now: datetime) -> HomeSummary:
    pet = PetRepository(db).get_owned(pet_id, owner_id)
    if pet is None:
        raise PetNotFoundError

    today = now.astimezone(ZoneInfo(settings.timezone)).date()
    prescriptions = PrescriptionRepository(db).active_for_pet(pet_id, today)
    reminders = ReminderRepository(db)
    progress = reminders.progress_by_prescription([row.id for row in prescriptions])
    courses = []
    for row in prescriptions:
        counts = progress.get(row.id, {})
        courses.append(
            HomeCourse(
                prescription_id=row.id,
                drug=row.drug,
                dosage=row.dosage,
                total=sum(counts.values()),
                done=counts.get(ReminderStatus.done, 0),
                skipped=counts.get(ReminderStatus.skipped, 0),
            )
        )
    tasks = reminders.list_for_owner(
        owner_id, pet_id=pet_id, date_to=today, status=ReminderStatus.pending
    )
    appointment = AppointmentRepository(db).next_for_pet(pet_id, now)
    return HomeSummary(
        pet=PetOut.model_validate(pet),
        active_courses=courses,
        today=[reminder_out(row, now) for row in tasks],
        next_appointment=(
            AppointmentOut.model_validate(appointment, from_attributes=True)
            if appointment is not None
            else None
        ),
    )
