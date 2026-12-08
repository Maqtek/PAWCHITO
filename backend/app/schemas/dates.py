"""Календарные даты API и границы по московскому времени."""

import re
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BeforeValidator
from pydantic_core import PydanticCustomError

from app.core.config import settings


def _calendar_date(value: object) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise PydanticCustomError("birth_date_format", "Дата в формате ГГГГ-ММ-ДД")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise PydanticCustomError("birth_date_invalid", "Несуществующая дата") from None
    return parsed


def _past_date(parsed: date) -> date:
    today = datetime.now(ZoneInfo(settings.timezone)).date()
    if not date(1900, 1, 1) <= parsed <= today:
        raise PydanticCustomError("birth_date_range", "Дата вне допустимого диапазона")
    return parsed


CalendarDate = Annotated[date, BeforeValidator(_calendar_date)]
PastDate = Annotated[CalendarDate, AfterValidator(_past_date)]
