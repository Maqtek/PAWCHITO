from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import (
    AppointmentReason,
    AppointmentStatus,
    CareStatus,
    ReminderSource,
    ReminderStatus,
)
from app.models.prescription import Prescription
from app.models.reminder import Reminder
from app.routers.deps import get_booking_now
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC

URL = "/api/reminders"
NOW = datetime(2026, 12, 9, 0, 0, 20, tzinfo=ZoneInfo("Europe/Moscow"))


def create_pet(client: TestClient, headers: dict[str, str]) -> int:
    result = client.post("/api/pets", headers=headers, json={"name": "Кот", "species": "cat"})
    assert result.status_code == 201
    return result.json()["id"]


def test_custom_reminder_lifecycle(
    client: TestClient, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: NOW)
    owner = auth_headers(make_user())
    other = auth_headers(make_user())
    pet_id = create_pet(client, owner)
    other_pet_id = create_pet(client, other)
    body = {
        "pet_id": pet_id,
        "title": "  Почистить зубы  ",
        "due_at": "2026-12-08T21:00:00Z",
        "repeat_interval_days": 7,
    }
    assert client.post(URL, json={}).status_code == 401
    assert client.get(URL, headers=auth_headers(make_user(UserRole.clinic))).status_code == 403
    for changes in (
        {"pet_id": other_pet_id},
        {"title": "Строка\n"},
        {"due_at": "2026-12-08T20:59:00Z"},
        {"due_at": "2026-12-09T00:01:00"},
        {"due_at": "2026-12-09T00:01:01+03:00"},
        {"due_at": "2027-12-10T00:00:00+03:00"},
        {"repeat_interval_days": 0},
        {"repeat_interval_days": True},
    ):
        invalid = client.post(URL, headers=owner, json=body | changes)
        assert invalid.status_code == 422, invalid.text
        assert invalid.json()["detail"][0]["loc"] == ["body", *changes]

    created = client.post(URL, headers=owner, json=body)
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["source"] == "custom" and row["title"] == "Почистить зубы"
    assert row["due_at"] == "2026-12-09T00:00:00+03:00" and row["is_overdue"] is True
    assert row["category"] == "routine" and row["series_id"] == row["id"]
    path = f"{URL}/{row['id']}"
    assert client.patch(path, headers=other, json={"title": "Чужое"}).status_code == 404
    assert client.delete(path, headers=other).status_code == 404
    assert client.patch(path, headers=owner, json={"title": None}).status_code == 422
    updated = client.patch(
        path, headers=owner, json={"title": "Вес", "repeat_interval_days": None, "category": "care"}
    )
    assert updated.status_code == 422
    updated = client.patch(path, headers=owner, json={"title": "Вес", "repeat_interval_days": None})
    assert updated.status_code == 200 and updated.json()["series_id"] is None
    assert updated.json()["due_at"] == row["due_at"]
    resume = client.patch(path, headers=owner, json={"repeat_interval_days": 3}).json()
    assert resume["series_id"] == row["id"]

    for filters in (
        {"pet_id": other_pet_id},
        {"prescription_id": 999999},
        {"date_from": "2026-12-9"},
        {"date_from": "2026-12-10", "date_to": "2026-12-09"},
    ):
        bad = client.get(URL, headers=owner, params=filters)
        assert bad.status_code == 422
        assert bad.json()["detail"][0]["loc"][0] == "query"

    filters = {"pet_id": pet_id, "status": "pending", "date_from": "2026-12-09"}
    assert client.get(URL, headers=owner, params=filters).json() == [resume]
    assert client.get(URL, headers=owner, params={"date_to": "2026-12-08"}).json() == []
    assert client.get(URL, headers=other).json() == []
    assert client.delete(path, headers=owner).status_code == 204
    assert client.delete(path, headers=owner).status_code == 404
    assert client.post(f"/api/pets/{pet_id}/archive", headers=owner).status_code == 200
    invalid = client.post(URL, headers=owner, json=body)
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["body", "pet_id"]


def test_course_permissions_and_archive_keep_only_marked_reminders(
    client: TestClient, db: Session, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: NOW)
    owner = auth_headers(make_user())
    other = auth_headers(make_user())
    pet_id = create_pet(client, owner)
    clinic = Clinic(**CLINIC)
    vet = Vet(clinic=clinic, full_name="Петров")
    db.add(vet)
    db.flush()
    visit = Appointment(
        pet_id=pet_id,
        clinic_id=clinic.id,
        vet_id=vet.id,
        slot_start=NOW.replace(second=0) - timedelta(hours=1),
        reason=AppointmentReason.checkup,
        status=AppointmentStatus.completed,
        completed_at=NOW,
        conclusion="Осмотр завершён",
        care_status=CareStatus.routine,
    )
    rx = Prescription(
        appointment=visit,
        drug="Лекарство",
        dosage="1 таблетка",
        times=[NOW.time().replace(second=0)],
        duration_days=1,
        start_date=NOW.date(),
    )
    db.add(rx)
    db.flush()
    course = Reminder(
        pet_id=pet_id,
        source=ReminderSource.prescription,
        prescription_id=rx.id,
        title="Лекарство, 1 таблетка",
        due_at=NOW + timedelta(hours=1),
    )
    history = Reminder(
        pet_id=pet_id,
        source=ReminderSource.custom,
        title="Уход",
        due_at=NOW - timedelta(days=1),
        status=ReminderStatus.done,
        done_at=NOW,
    )
    db.add_all([course, history])
    db.flush()

    for item, expected in ((course, 403), (history, 409)):
        path = f"{URL}/{item.id}"
        assert client.patch(path, headers=owner, json={"title": "Новое"}).status_code == expected
        assert client.delete(path, headers=owner).status_code == expected

    filtered = client.get(URL, headers=owner, params={"prescription_id": rx.id})
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()] == [course.id]
    foreign = client.get(URL, headers=other, params={"prescription_id": rx.id})
    assert foreign.status_code == 422
    assert foreign.json()["detail"][0]["loc"] == ["query", "prescription_id"]
    completed = client.post(f"{URL}/{course.id}/done", headers=owner)
    assert completed.status_code == 200
    assert completed.json()["next"] is None
    assert completed.json()["reminder"]["status"] == "done"
    assert completed.json()["reminder"]["prescription_id"] == rx.id

    pending_dose = Reminder(
        pet_id=pet_id,
        source=ReminderSource.prescription,
        prescription_id=rx.id,
        title=course.title,
        due_at=course.due_at + timedelta(hours=4),
    )
    db.add(pending_dose)
    db.flush()
    new_task = {"title": "Своё дело", "due_at": "2026-12-09T01:00:00+03:00"}
    recurring = client.post(
        URL, headers=owner, json={**new_task, "pet_id": pet_id, "repeat_interval_days": 2}
    )
    assert recurring.status_code == 201
    recurring_id = recurring.json()["id"]
    skipped = client.post(f"{URL}/{recurring_id}/skip", headers=owner)
    assert skipped.status_code == 200
    next_id = skipped.json()["next"]["id"]

    second_pet = create_pet(client, owner)
    second_pet_task = client.post(URL, headers=owner, json={**new_task, "pet_id": second_pet})
    assert second_pet_task.status_code == 201

    archive = client.post(f"/api/pets/{pet_id}/archive", headers=owner)
    assert archive.status_code == 200
    assert archive.json()["deleted_reminders"] == 2
    assert (
        client.post(f"/api/pets/{pet_id}/archive", headers=owner).json()["deleted_reminders"] == 0
    )
    kept = client.get(URL, headers=owner, params={"pet_id": pet_id}).json()
    assert {item["id"]: item["status"] for item in kept} == {
        history.id: "done",
        course.id: "done",
        recurring_id: "skipped",
    }
    assert {item["done_at"] for item in kept} == {NOW.isoformat()}
    assert client.post(f"{URL}/{next_id}/done", headers=owner).status_code == 404
    assert client.post(f"{URL}/{pending_dose.id}/skip", headers=owner).status_code == 404
    assert client.get(URL, headers=owner, params={"pet_id": second_pet}).json() == [
        second_pet_task.json()
    ]


def test_mark_reminders_by_moscow_day_and_keep_series_schedule(
    client: TestClient, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = NOW
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    owner = auth_headers(make_user())
    other = auth_headers(make_user())
    pet_id = create_pet(client, owner)

    def create(due_at: str, interval: int | None = None) -> int:
        response = client.post(
            URL,
            headers=owner,
            json={
                "pet_id": pet_id,
                "title": "Уход",
                "due_at": due_at,
                "repeat_interval_days": interval,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    today = create("2026-12-09T23:59:00+03:00")
    tomorrow = create("2026-12-09T21:00:00Z")
    first = create("2026-12-09T00:01:00+03:00", interval=3)

    assert client.post(f"{URL}/{today}/done").status_code == 401
    assert client.post(f"{URL}/{today}/skip", headers=other).status_code == 404
    blocked = client.post(f"{URL}/{tomorrow}/skip", headers=owner)
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Дело ещё не наступило"

    done = client.post(f"{URL}/{today}/done", headers=owner)
    assert done.status_code == 200 and done.json()["next"] is None
    assert done.json()["reminder"]["status"] == "done"
    assert datetime.fromisoformat(done.json()["reminder"]["done_at"]) == now
    repeated = client.post(f"{URL}/{today}/skip", headers=owner)
    assert repeated.status_code == 409
    assert repeated.json()["detail"] == "Дело уже отмечено"

    now = NOW + timedelta(days=10)
    skipped = client.post(f"{URL}/{first}/skip", headers=owner).json()
    assert skipped["reminder"]["status"] == "skipped"
    assert datetime.fromisoformat(skipped["reminder"]["done_at"]) == now
    second = skipped["next"]
    assert second["series_id"] == first
    assert second["due_at"] == "2026-12-12T00:01:00+03:00"
    assert second["status"] == "pending" and second["is_overdue"] is True
    assert second["done_at"] is None and second["repeat_interval_days"] == 3
    assert client.post(f"{URL}/{first}/done", headers=owner).status_code == 409

    second_id = second["id"]
    third = client.post(f"{URL}/{second_id}/done", headers=owner).json()["next"]
    assert third["due_at"] == "2026-12-15T00:01:00+03:00" and third["series_id"] == first
    rows = client.get(URL, headers=owner, params={"status": "pending"}).json()
    assert [row["id"] for row in rows] == [tomorrow, third["id"]]
