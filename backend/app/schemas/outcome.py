import re
from typing import Annotated, Any

from pydantic import BaseModel, Field, StrictInt, StringConstraints, field_validator
from pydantic_core import PydanticCustomError

from app.models.enums import CareStatus, PetSex
from app.schemas.appointment import AppointmentOut
from app.schemas.condition import ConditionCreate
from app.schemas.dates import CalendarDate
from app.schemas.fields import NotNull, _text_without_control_chars
from app.schemas.observation import Weight
from app.schemas.pet import PetFields
from app.schemas.vaccination import VaccinationFields, VaccinationName


def _without_null(schema: dict[str, Any]) -> None:
    branches = schema.pop("anyOf")
    schema.update(next(branch for branch in branches if branch.get("type") != "null"))
    schema.pop("default", None)


class PrescriptionCreate(BaseModel):
    drug: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    dosage: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    times: Annotated[list[str], Field(min_length=1, max_length=6)]
    duration_days: Annotated[StrictInt, Field(ge=1, le=90)]
    start_date: Annotated[CalendarDate | None, NotNull] = Field(
        default=None, json_schema_extra=_without_null
    )

    @field_validator("drug", "dosage", mode="before")
    @classmethod
    def validate_text(cls, value: object) -> object:
        return _text_without_control_chars(value) if isinstance(value, str) else value

    @field_validator("times")
    @classmethod
    def validate_times(cls, values: list[str]) -> list[str]:
        if any(not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value) for value in values):
            raise PydanticCustomError("dose_time_format", "Время приёма — ЧЧ:ММ")
        if len(set(values)) != len(values):
            raise PydanticCustomError("dose_time_duplicate", "Время приёма не должно повторяться")
        return sorted(values)


class OutcomeVaccinationCreate(VaccinationFields):
    name: VaccinationName
    date: CalendarDate


class PetUpdateByClinic(PetFields):
    weight: Annotated[Weight | None, NotNull] = Field(default=None, json_schema_extra=_without_null)
    sex: Annotated[PetSex | None, NotNull] = Field(default=None, json_schema_extra=_without_null)


class OutcomeCreate(BaseModel):
    conclusion: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    recommendations: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None
    ) = None
    care_status: CareStatus
    prescriptions: Annotated[list[PrescriptionCreate], Field(max_length=10)] = Field(
        default_factory=list
    )
    vaccinations: Annotated[list[OutcomeVaccinationCreate], Field(max_length=5)] = Field(
        default_factory=list
    )
    conditions: Annotated[list[ConditionCreate], Field(max_length=5)] = Field(default_factory=list)
    pet_update: PetUpdateByClinic = Field(default_factory=PetUpdateByClinic)

    @field_validator("conclusion", "recommendations", mode="before")
    @classmethod
    def validate_multiline(cls, value: object) -> object:
        if isinstance(value, str):
            _text_without_control_chars(value.replace("\n", ""))
        return value


class OutcomeResult(BaseModel):
    appointment: AppointmentOut
    created_reminders: int
