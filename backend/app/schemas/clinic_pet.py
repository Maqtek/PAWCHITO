from typing import Annotated

from pydantic import BaseModel, Field

from app.models.enums import PetSex
from app.schemas.appointment import AppointmentOut
from app.schemas.condition import ConditionOut
from app.schemas.dates import PastDate
from app.schemas.fields import NotNull, omit_null_schema
from app.schemas.observation import Weight
from app.schemas.pet import PetFields, PetOut
from app.schemas.vaccination import VaccinationOut


class ClinicPetCard(BaseModel):
    pet: PetOut
    conditions: list[ConditionOut]
    vaccinations: list[VaccinationOut]
    appointments: list[AppointmentOut]


class ClinicPetUpdate(PetFields):
    sex: Annotated[PetSex | None, NotNull] = Field(default=None, json_schema_extra=omit_null_schema)


class WeightCreate(BaseModel):
    date: PastDate
    weight: Weight


class PetPhoto(BaseModel):
    photo_url: str
