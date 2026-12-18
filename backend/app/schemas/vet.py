from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, field_validator
from pydantic.json_schema import SkipJsonSchema

from app.schemas.fields import FullName, NotNull, _text_without_control_chars

Specialization = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class VetFields(BaseModel):
    specialization: Specialization | None = None

    @field_validator("specialization", "full_name", mode="before", check_fields=False)
    @classmethod
    def reject_control_chars(cls, value: object) -> object:
        return _text_without_control_chars(value) if isinstance(value, str) else value

    @field_validator("specialization")
    @classmethod
    def empty_to_none(cls, value: str | None) -> str | None:
        return value or None


class VetCreate(VetFields):
    full_name: FullName


class VetUpdate(VetFields):
    full_name: Annotated[FullName | SkipJsonSchema[None], NotNull] = None
    on_vacation: Annotated[StrictBool | SkipJsonSchema[None], NotNull] = None


class VetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    clinic_id: int
    full_name: str
    specialization: str | None
    on_vacation: bool
    archived_at: datetime | None
