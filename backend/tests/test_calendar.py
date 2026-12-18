from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.main import app
from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import (
    AppointmentReason,
    AppointmentStatus,
    CancelledBy,
    ReminderSource,
    ReminderStatus,
)
from app.models.health import Vaccination
from app.models.pet import Pet
from app.models.reminder import Reminder
from app.routers.deps import get_booking_now
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC


def test_calendar_groups_moscow_events_for_owned_pet(
    client: TestClient, db: Session, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    midnight = datetime(2026, 12, 9, tzinfo=ZoneInfo("Europe/Moscow"))
    now = (midnight + timedelta(minutes=1)).astimezone(UTC)
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    owner = make_user()
    other = make_user()
    pet = Pet(owner=owner, name="Кот", species="cat")
    archived = Pet(owner=owner, name="Архив", species="cat", archived_at=now)
    foreign = Pet(owner=other, name="Чужой", species="cat")
    vet = Vet(clinic=Clinic(**CLINIC), full_name="Петров")
    db.add_all([pet, archived, foreign, vet])
    db.flush()

    def reminder(days: int, state: ReminderStatus = ReminderStatus.pending) -> Reminder:
        row = Reminder(
            pet_id=pet.id,
            source=ReminderSource.custom,
            title=f"Уход {days}",
            due_at=midnight + timedelta(days=days),
            status=state,
            done_at=now if state == ReminderStatus.done else None,
        )
        db.add(row)
        db.flush()
        return row

    def appointment(days: int, state: AppointmentStatus) -> Appointment:
        row = Appointment(
            clinic_id=vet.clinic_id,
            vet_id=vet.id,
            pet_id=pet.id,
            slot_start=midnight + timedelta(days=days),
            reason=AppointmentReason.vaccination,
            status=state,
        )
        if state == AppointmentStatus.cancelled:
            row.cancelled_by = CancelledBy.owner
            row.cancelled_at = now
        db.add(row)
        db.flush()
        return row

    def vaccine(
        name: str, due: int | None, *, administered: date = date(2026, 1, 1)
    ) -> Vaccination:
        row = Vaccination(
            pet_id=pet.id,
            name=name,
            date=administered,
            next_date=midnight.date() + timedelta(days=due) if due is not None else None,
        )
        db.add(row)
        db.flush()
        return row

    overdue = reminder(-10)
    first = reminder(0)
    second = reminder(0)
    visit = appointment(0, AppointmentStatus.confirmed)
    booster = vaccine("Рабис", 0)
    tomorrow = reminder(1)
    last = reminder(30)

    reminder(31)
    reminder(0, ReminderStatus.done)
    appointment(-1, AppointmentStatus.confirmed)
    appointment(1, AppointmentStatus.cancelled)
    vaccine("Просроченная", -1)
    vaccine("Заменённая", 1)
    vaccine("заменённая", None, administered=date(2026, 11, 1))

    url = "/api/calendar"
    headers = auth_headers(owner)
    assert client.get(url).status_code == 401
    assert client.get(url, headers=auth_headers(make_user(UserRole.clinic))).status_code == 403
    for params in ({}, {"pet_id": "abc"}):
        invalid = client.get(url, headers=headers, params=params)
        assert invalid.status_code == 422
        assert invalid.json()["detail"][0]["loc"] == ["query", "pet_id"]
    for pet_id in (foreign.id, 999999):
        assert client.get(url, headers=headers, params={"pet_id": pet_id}).status_code == 404
    assert client.get(url, headers=headers, params={"pet_id": archived.id}).json() == {
        "today": [],
        "tomorrow": [],
        "later": [],
    }

    response = client.get(url, headers=headers, params={"pet_id": pet.id})
    assert response.status_code == 200, response.text
    result = response.json()
    assert [(item["type"], item["id"]) for item in result["today"]] == [
        ("reminder", overdue.id),
        ("reminder", first.id),
        ("reminder", second.id),
        ("appointment", visit.id),
        ("vaccination_due", booster.id),
    ]
    assert result["today"][1] == {
        "type": "reminder",
        "id": first.id,
        "at": midnight.isoformat(),
        "title": "Уход 0",
        "category": "routine",
        "status": "pending",
        "is_overdue": True,
        "source": "custom",
        "repeat_interval_days": None,
    }
    assert result["today"][3] == {
        "type": "appointment",
        "id": visit.id,
        "at": midnight.isoformat(),
        "title": "Вакцинация",
        "category": "prevention",
        "status": "confirmed",
        "clinic": {"id": vet.clinic_id, "name": vet.clinic.name},
        "vet": {"id": vet.id, "full_name": vet.full_name},
    }
    assert result["today"][4]["at"] == "2026-12-09"
    assert [item["id"] for item in result["tomorrow"]] == [tomorrow.id]
    assert result["tomorrow"][0]["is_overdue"] is False
    assert [item["id"] for item in result["later"]] == [last.id]


def test_calendar_compares_vaccine_names_with_unicode_case_rules(db: Session) -> None:
    """lower() в календаре не зависит от локали базы: на локали C кириллица
    иначе не меняет регистр, и устаревший срок прививки остаётся (миграция 0014).
    """
    view = db.scalar(text("SELECT pg_get_viewdef('calendar_events'::regclass)"))
    assert view is not None
    assert "lower((later.name)::text)" not in view
    normalized_view = view.replace('"', "")
    assert "COLLATE pg_unicode_fast" in normalized_view or "COLLATE und-x-icu" in normalized_view
    # то самое сравнение из представления — на данных с сортировкой C, как на базе с локалью C
    collation = "pg_unicode_fast" if "pg_unicode_fast" in view else "und-x-icu"
    same = db.scalar(
        text(
            f'SELECT lower((CAST(:a AS text) COLLATE "C") COLLATE "{collation}") '
            f'= lower((CAST(:b AS text) COLLATE "C") COLLATE "{collation}")'
        ),
        {"a": "Заменённая", "b": "заменённая"},
    )
    assert same is True


def test_latest_vaccination_due_ignores_case(db: Session, make_user: Callable[..., User]) -> None:
    owner = make_user()
    pet = Pet(owner=owner, name="Кот", species="cat")
    other = Pet(owner=owner, name="Пёс", species="dog")
    db.add_all([pet, other])
    db.flush()

    def vaccine(target: Pet, name: str, month: int) -> Vaccination:
        return Vaccination(
            pet_id=target.id, name=name, date=date(2026, month, 1), next_date=date(2027, month, 1)
        )

    latest = vaccine(pet, "бешенство", 2)
    distinct = vaccine(pet, "Другая", 1)
    db.add_all([vaccine(pet, "БЕШЕНСТВО", 1), latest, distinct, vaccine(other, "Бешенство", 3)])
    db.flush()
    ids = db.scalars(
        text("SELECT id FROM calendar_events WHERE pet_id=:pet AND type='vaccination_due'"),
        {"pet": pet.id},
    )
    assert set(ids) == {latest.id, distinct.id}
