from datetime import datetime
from typing import Protocol

from app.schemas.appointment import AppointmentCreate, AppointmentOut


class AppointmentNotFoundError(Exception):
    """Запись отсутствует или принадлежит другому владельцу."""


class AppointmentConflictError(Exception):
    """Занятый слот или недопустимая отмена."""


class AppointmentFieldError(Exception):
    """Ошибка поля, которую можно определить только по данным из БД."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


class AppointmentService(Protocol):
    def create(self, owner_id: int, data: AppointmentCreate, now: datetime) -> AppointmentOut: ...

    def get_owned(self, appointment_id: int, owner_id: int) -> AppointmentOut: ...

    def cancel(self, appointment_id: int, owner_id: int, now: datetime) -> AppointmentOut: ...
