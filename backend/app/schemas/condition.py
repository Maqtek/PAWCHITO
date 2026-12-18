from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator
from pydantic.json_schema import SkipJsonSchema

from app.models.enums import ConditionKind, DataSource
from app.schemas.fields import NotNull, _text_without_control_chars

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class ConditionFields(BaseModel):
    description: Description | None = None

    @field_validator("title", mode="before", check_fields=False)
    @classmethod
    def validate_title(cls, value: object) -> object:
        return _text_without_control_chars(value) if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, value: object) -> object:
        if isinstance(value, str):
            # LF разрешён. Проверяем исходную строку до обрезки пробелов,
            # чтобы табуляция или CR на краю строки тоже дали 422.
            _text_without_control_chars(value.replace("\n", ""))
        return value

    @field_validator("description")
    @classmethod
    def empty_description_to_none(cls, value: str | None) -> str | None:
        return value or None


class ConditionCreate(ConditionFields):
    kind: ConditionKind
    title: Title


class ConditionUpdate(ConditionFields):
    kind: Annotated[ConditionKind | SkipJsonSchema[None], NotNull] = None
    title: Annotated[Title | SkipJsonSchema[None], NotNull] = None


class ConditionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pet_id: int
    kind: ConditionKind
    title: str
    description: str | None
    source: DataSource
    archived_at: datetime | None
