"""Запросы к представлению calendar_events (этап 11)."""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Row, and_, select
from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.clinic import Clinic
from app.models.reminder import Reminder
from app.models.vet import Vet
from app.models.views import calendar_events as ce

CALENDAR_DAYS = 30


class CalendarRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def events(self, pet_id: int, today: date) -> Sequence[Row[Any]]:
        """События календаря по Р-65: просроченные дела, сегодня и до сегодня + 30 дней.

        Прошедшие записи и просроченные сроки прививок не попадают; дела дальше
        30 дней — тоже. Группы today / tomorrow / later сервис делит по колонке day.
        """
        until = today + timedelta(days=CALENDAR_DAYS)
        stmt = (
            select(
                ce,
                Reminder.status.label("reminder_status"),
                Reminder.source,
                Reminder.repeat_interval_days,
                Appointment.status.label("appointment_status"),
                Clinic.id.label("clinic_id"),
                Clinic.name.label("clinic_name"),
                Vet.id.label("vet_id"),
                Vet.full_name.label("vet_name"),
            )
            .select_from(ce)
            .outerjoin(Reminder, and_(ce.c.type == "reminder", Reminder.id == ce.c.id))
            .outerjoin(Appointment, and_(ce.c.type == "appointment", Appointment.id == ce.c.id))
            .outerjoin(Clinic, Clinic.id == Appointment.clinic_id)
            .outerjoin(Vet, Vet.id == Appointment.vet_id)
            .where(
                ce.c.pet_id == pet_id,
                ce.c.day <= until,
                # просроченными бывают только дела; остальное — с сегодняшнего дня
                (ce.c.type == "reminder") | (ce.c.day >= today),
            )
            .order_by(ce.c.at, ce.c.type_order, ce.c.id)
        )
        return self.session.execute(stmt).all()
