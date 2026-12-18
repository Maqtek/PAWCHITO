from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    StrictInt,
    StringConstraints,
    field_validator,
)
from pydantic_core import PydanticCustomError

from app.models.enums import AppointmentReason, AppointmentStatus, CancelledBy
from app.schemas.dates import CalendarDate
from app.schemas.fields import _text_without_control_chars
from app.schemas.pet import ClinicRef
from app.schemas.vaccination import VaccinationOut

Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


def _validate_comment(value: object) -> object:
    if isinstance(value, str):
        _text_without_control_chars(value.replace("\n", ""))
    return value


class AppointmentCreate(BaseModel):
    pet_id: StrictInt
    vet_id: StrictInt
    slot_start: AwareDatetime
    reason: AppointmentReason
    reason_comment: Comment | None = None

    @field_validator("slot_start", mode="before")
    @classmethod
    def validate_slot_string(cls, value: object) -> object:
        if not isinstance(value, str) or "T" not in value:
            raise PydanticCustomError("slot_format", "Укажите дату и время ISO 8601 со смещением")
        return value

    @field_validator("reason_comment", mode="before")
    @classmethod
    def validate_comment(cls, value: object) -> object:
        return _validate_comment(value)

    @field_validator("reason_comment")
    @classmethod
    def empty_comment_to_none(cls, value: str | None) -> str | None:
        return value or None


class ClinicAppointmentFilters(BaseModel):
    status: AppointmentStatus | None = None
    date_from: CalendarDate | None = None
    date_to: CalendarDate | None = None
    vet_id: int | None = None
    awaiting_outcome: bool = False
    requires_decision: bool = False

    @field_validator("awaiting_outcome", "requires_decision", mode="before")
    @classmethod
    def validate_flag(cls, value: object) -> object:
        if isinstance(value, bool) or value in ("true", "false"):
            return value
        raise PydanticCustomError("booking_flag", "Укажите true или false")


class ClinicAppointmentCancel(BaseModel):
    comment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

    @field_validator("comment", mode="before")
    @classmethod
    def validate_comment(cls, value: object) -> object:
        return _validate_comment(value)


class AppointmentPetRef(BaseModel):
    id: int
    name: str


class AppointmentVetRef(BaseModel):
    id: int
    full_name: str


class PrescriptionOut(BaseModel):
    id: int
    drug: str
    dosage: str
    times: list[str]
    duration_days: int
    start_date: date


class AppointmentOutcomeOut(BaseModel):
    conclusion: str
    recommendations: str | None
    care_status: Literal["routine", "attention", "treatment", "recovery", "prevention"]
    completed_at: datetime
    prescriptions: list[PrescriptionOut]
    vaccinations: list[VaccinationOut]


class AppointmentOut(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: int
    pet: AppointmentPetRef
    clinic: ClinicRef
    vet: AppointmentVetRef
    slot_start: datetime
    slot_end: datetime
    reason: AppointmentReason
    reason_comment: str | None
    status: AppointmentStatus
    cancelled_by: CancelledBy | None
    clinic_comment: str | None
    outcome: AppointmentOutcomeOut | None = None
