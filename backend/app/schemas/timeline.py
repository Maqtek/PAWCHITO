from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.appointment import AppointmentOut, PrescriptionOut
from app.schemas.observation import ObservationOut
from app.schemas.vaccination import VaccinationOut


class TimelineAppointment(BaseModel):
    type: Literal["appointment"]
    date: date
    data: AppointmentOut


class TimelinePrescription(BaseModel):
    type: Literal["prescription"]
    date: date
    data: PrescriptionOut


class TimelineVaccination(BaseModel):
    type: Literal["vaccination"]
    date: date
    data: VaccinationOut


class TimelineObservation(BaseModel):
    type: Literal["observation"]
    date: date
    data: ObservationOut


TimelineItem = Annotated[
    TimelineAppointment | TimelinePrescription | TimelineVaccination | TimelineObservation,
    Field(discriminator="type"),
]
