from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)
from pydantic.json_schema import SkipJsonSchema

from app.models.enums import PetSex, PetSpecies
from app.schemas.dates import PastDate
from app.schemas.fields import NotNull, _text_without_control_chars


def _check_text(value: object) -> object:
    return _text_without_control_chars(value) if isinstance(value, str) else value


PetName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
    BeforeValidator(_check_text),
]
Breed = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=100),
    BeforeValidator(_check_text),
    AfterValidator(lambda value: value or None),
]


class PetFields(BaseModel):
    breed: Breed | None = None
    birth_date: PastDate | None = None


class PetCreate(PetFields):
    name: PetName
    species: PetSpecies
    sex: PetSex = Field(default_factory=lambda: PetSex.unknown)


class PetUpdate(PetFields):
    name: Annotated[PetName | SkipJsonSchema[None], NotNull] = None
    species: Annotated[PetSpecies | SkipJsonSchema[None], NotNull] = None
    sex: Annotated[PetSex | SkipJsonSchema[None], NotNull] = None


class ClinicRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class PetOut(BaseModel):
    model_config = ConfigDict(
        from_attributes=True, json_schema_serialization_defaults_required=True
    )

    id: int
    owner_id: int
    name: str
    species: PetSpecies
    breed: str | None
    birth_date: date | None
    sex: PetSex
    archived_at: datetime | None
    # Фото и статус ухода заполняются при реализации итога приёма (этап 9).
    photo_url: str | None = None
    care_status: Literal["routine", "attention", "treatment", "recovery", "prevention"] | None = (
        None
    )
    care_status_set_at: datetime | None = None
    care_status_clinic: ClinicRef | None = None


class PetArchived(BaseModel):
    pet: PetOut
    cancelled_appointments: int
    deleted_reminders: int
