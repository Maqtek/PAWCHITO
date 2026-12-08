import datetime as dt
from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema
from pydantic_core import PydanticCustomError

from app.models.enums import DataSource, Level
from app.schemas.dates import PastDate
from app.schemas.fields import NotNull, _text_without_control_chars

EMPTY_MESSAGE = "Заполните хотя бы одно поле, кроме даты"
OBSERVATION_FIELDS = ("weight", "appetite", "energy", "symptoms", "note")


class ObservationFields(BaseModel):
    weight: Annotated[StrictFloat, Field(ge=0.1, le=200)] | None = None
    appetite: Level | None = None
    energy: Level | None = None
    symptoms: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

    @field_validator("weight")
    @classmethod
    def check_precision(cls, value: float | None) -> float | None:
        if value is not None and Decimal(str(value)) != round(Decimal(str(value)), 2):
            raise PydanticCustomError(
                "weight_precision", "Вес: не больше двух знаков после запятой"
            )
        return value

    @field_validator("symptoms", "note", mode="before")
    @classmethod
    def check_text(cls, value: object) -> object:
        if isinstance(value, str):
            _text_without_control_chars(value.replace("\n", ""))
        return value

    @field_validator("symptoms", "note")
    @classmethod
    def empty_to_none(cls, value: str | None) -> str | None:
        return value or None


class ObservationCreate(ObservationFields):
    date: PastDate

    @model_validator(mode="after")
    def require_content(self) -> Self:
        if all(getattr(self, field) is None for field in OBSERVATION_FIELDS):
            raise PydanticCustomError("empty_observation", EMPTY_MESSAGE)
        return self


class ObservationUpdate(ObservationFields):
    date: Annotated[PastDate | SkipJsonSchema[None], NotNull] = None


class ObservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pet_id: int
    date: dt.date
    weight: float | None
    appetite: Level | None
    energy: Level | None
    symptoms: str | None
    note: str | None
    source: DataSource
