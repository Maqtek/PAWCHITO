"""Клиника для администратора (контракты, раздел 9)."""

from datetime import datetime, time
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from app.schemas.fields import (
    ClinicAddress,
    ClinicName,
    HalfHour,
    NewEmail,
    NotNull,
    Phone,
    TimeOut,
    WorkDays,
)
from app.schemas.user import UserOut

# Числа строго: строки "55.7" и true/false не проходят; NaN и бесконечность — тоже
Latitude = Annotated[float, Field(strict=True, ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180, allow_inf_nan=False)]


class Location(BaseModel):
    """Точка клиники на карте, градусы WGS 84 (Р-67): {"lat": 55.751244, "lng": 37.618423}."""

    lat: Latitude
    lng: Longitude


class ClinicIn(BaseModel):
    """POST /admin/clinics."""

    name: ClinicName
    address: ClinicAddress
    phone: Phone
    opens_at: HalfHour
    closes_at: HalfHour
    work_days: WorkDays
    location: Location | None = None  # необязательно: точку можно поставить позже

    @field_validator("closes_at")
    @classmethod
    def _closes_after_opens(cls, closes_at: time, info: ValidationInfo) -> time:
        # opens_at объявлен раньше: если он прошёл проверку, он уже в info.data
        opens_at = info.data.get("opens_at")
        if opens_at is not None and closes_at <= opens_at:
            raise PydanticCustomError("closes_before_opens", "Закрытие — позже открытия")
        return closes_at


class ClinicUpdate(BaseModel):
    """PATCH /admin/clinics/{id}: только присланные поля; порядок часов проверяет сервис —
    по итоговым значениям, новое плюс сохранённое (Р-34).

    Явный null — 422 во всех полях, кроме location: там null убирает точку с карты (Р-67).
    """

    name: Annotated[ClinicName | None, NotNull] = None
    address: Annotated[ClinicAddress | None, NotNull] = None
    phone: Annotated[Phone | None, NotNull] = None
    opens_at: Annotated[HalfHour | None, NotNull] = None
    closes_at: Annotated[HalfHour | None, NotNull] = None
    work_days: Annotated[WorkDays | None, NotNull] = None
    location: Location | None = None


class ClinicAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    is_active: bool


class ClinicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
    phone: str
    opens_at: TimeOut
    closes_at: TimeOut
    work_days: list[int]
    location: Location | None  # null — точка не задана, клиники нет на карте


class AdminClinicOut(ClinicOut):
    """AdminClinic из контрактов: Clinic и поля администратора."""

    archived_at: datetime | None
    account: ClinicAccountOut | None
    future_appointments_count: int = 0


class ClinicArchivedOut(BaseModel):
    clinic: AdminClinicOut
    cancelled_appointments: int


class ClinicAccountIn(BaseModel):
    """POST /admin/clinics/{id}/account — правила email как при регистрации (Р-32)."""

    email: NewEmail


class ClinicAccountCreatedOut(BaseModel):
    user: UserOut
    temporary_password: str  # показывается один раз


class ClinicPasswordResetOut(BaseModel):
    """POST /admin/clinics/{id}/account/reset-password."""

    temporary_password: str
