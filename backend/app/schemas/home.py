from pydantic import BaseModel

from app.schemas.appointment import AppointmentOut
from app.schemas.pet import PetOut
from app.schemas.reminder import ReminderOut


class CourseSummary(BaseModel):
    prescription_id: int
    total: int
    done: int
    skipped: int


class PrescriptionProgress(CourseSummary):
    pending: int


class HomeCourse(CourseSummary):
    drug: str
    dosage: str


class HomeSummary(BaseModel):
    pet: PetOut
    active_courses: list[HomeCourse]
    today: list[ReminderOut]
    next_appointment: AppointmentOut | None
