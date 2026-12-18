from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.models.enums import AppointmentStatus, EventCategory, ReminderSource, ReminderStatus
from app.schemas.appointment import AppointmentVetRef
from app.schemas.pet import ClinicRef


class EventFields(BaseModel):
    id: int
    title: str
    category: EventCategory


class CalendarReminderEvent(EventFields):
    type: Literal["reminder"]
    at: datetime
    status: ReminderStatus
    is_overdue: bool
    source: ReminderSource
    repeat_interval_days: int | None


class CalendarAppointmentEvent(EventFields):
    type: Literal["appointment"]
    at: datetime
    status: AppointmentStatus
    clinic: ClinicRef
    vet: AppointmentVetRef


class CalendarVaccinationEvent(EventFields):
    type: Literal["vaccination_due"]
    at: date


CalendarEvent = Annotated[
    CalendarReminderEvent | CalendarAppointmentEvent | CalendarVaccinationEvent,
    Field(discriminator="type"),
]


class CalendarOut(BaseModel):
    today: list[CalendarEvent]
    tomorrow: list[CalendarEvent]
    later: list[CalendarEvent]
