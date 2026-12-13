from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    Field,
    StrictInt,
    StringConstraints,
)
from pydantic_core import PydanticCustomError

from app.models.enums import EventCategory, ReminderSource, ReminderStatus
from app.schemas.dates import CalendarDate
from app.schemas.fields import NotNull, _text_without_control_chars, omit_null_schema


def _check_title(value: object) -> object:
    return _text_without_control_chars(value) if isinstance(value, str) else value


def _check_timestamp(value: object) -> object:
    if not isinstance(value, str) or "T" not in value:
        raise PydanticCustomError(
            "reminder_time_format", "Укажите дату и время ISO 8601 со смещением"
        )
    return value


def _whole_minute(value: datetime) -> datetime:
    if value.second or value.microsecond:
        raise PydanticCustomError("reminder_minute_precision", "Время дела — с точностью до минуты")
    return value


Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    BeforeValidator(_check_title),
]
DueAt = Annotated[AwareDatetime, BeforeValidator(_check_timestamp), AfterValidator(_whole_minute)]
RepeatInterval = Annotated[StrictInt, Field(ge=1, le=365)]


class ReminderCreate(BaseModel):
    pet_id: StrictInt
    title: Title
    due_at: DueAt
    category: EventCategory = EventCategory.routine
    repeat_interval_days: RepeatInterval | None = None


class ReminderUpdate(BaseModel):
    title: Annotated[Title | None, NotNull] = Field(
        default=None, json_schema_extra=omit_null_schema
    )
    due_at: Annotated[DueAt | None, NotNull] = Field(
        default=None, json_schema_extra=omit_null_schema
    )
    category: Annotated[EventCategory | None, NotNull] = Field(
        default=None, json_schema_extra=omit_null_schema
    )
    repeat_interval_days: RepeatInterval | None = None


class ReminderFilters(BaseModel):
    pet_id: int | None = None
    date_from: CalendarDate | None = None
    date_to: CalendarDate | None = None
    status: ReminderStatus | None = None
    prescription_id: int | None = None


class ReminderOut(BaseModel):
    id: int
    pet_id: int
    source: ReminderSource
    prescription_id: int | None
    title: str
    category: EventCategory
    due_at: datetime
    status: ReminderStatus
    is_overdue: bool
    done_at: datetime | None
    repeat_interval_days: int | None
    series_id: int | None


class ReminderMarked(BaseModel):
    reminder: ReminderOut
    next: ReminderOut | None
