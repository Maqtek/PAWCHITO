import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator
from pydantic.json_schema import SkipJsonSchema

from app.models.enums import DataSource
from app.schemas.dates import CalendarDate, PastDate
from app.schemas.fields import NotNull, _text_without_control_chars

VaccinationName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class VaccinationFields(BaseModel):
    next_date: CalendarDate | None = None

    @field_validator("name", mode="before", check_fields=False)
    @classmethod
    def validate_name(cls, value: object) -> object:
        return _text_without_control_chars(value) if isinstance(value, str) else value


class VaccinationCreate(VaccinationFields):
    name: VaccinationName
    date: PastDate


class VaccinationUpdate(VaccinationFields):
    name: Annotated[VaccinationName | SkipJsonSchema[None], NotNull] = None
    date: Annotated[PastDate | SkipJsonSchema[None], NotNull] = None


class VaccinationOut(BaseModel):
    model_config = ConfigDict(
        from_attributes=True, json_schema_serialization_defaults_required=True
    )

    id: int
    pet_id: int
    name: str
    date: dt.date
    next_date: dt.date | None
    source: DataSource
    # Связь с приёмом появится на этапе 9.
    appointment_id: int | None = None
