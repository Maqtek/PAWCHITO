from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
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
    CancelledBy,
    CareStatus,
    ReminderSource,
    ReminderStatus,
)
from app.models.pet import Pet
from app.models.prescription import Prescription
from app.models.reminder import Reminder
from app.routers.deps import get_booking_now
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC


def test_home_summary_and_course_progress(
    client: TestClient, db: Session, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    midnight = datetime(2026, 12, 9, tzinfo=ZoneInfo("Europe/Moscow"))
    now = (midnight + timedelta(minutes=1)).astimezone(UTC)
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    owner, other = make_user(), make_user()
    clinic_user = make_user(UserRole.clinic)
    clinic = Clinic(**CLINIC, account=clinic_user)
    vet = Vet(clinic=clinic, full_name="Петров")
    pet = Pet(owner=owner, name="Кот", species="cat")
    foreign = Pet(owner=other, name="Чужой", species="cat")
    db.add_all([vet, pet, foreign])
    db.flush()
    past = midnight - timedelta(days=4)
    pet.set_care_status(CareStatus.treatment, clinic.id, past)

    def visit(at: datetime, state: AppointmentStatus, animal: Pet = pet) -> Appointment:
        row = Appointment(
            clinic_id=clinic.id,
            vet_id=vet.id,
            pet_id=animal.id,
            slot_start=at,
            reason=AppointmentReason.checkup,
            status=state,
        )
        if state == AppointmentStatus.completed:
            row.completed_at = at + timedelta(minutes=25)
            row.conclusion = "Осмотр завершён"
            row.care_status = CareStatus.treatment
        if state == AppointmentStatus.cancelled:
            row.cancelled_by = CancelledBy.owner
            row.cancelled_at = now
        db.add(row)
        db.flush()
        return row

    completed = visit(past, AppointmentStatus.completed)
    visit(midnight, AppointmentStatus.confirmed)
    visit(midnight + timedelta(minutes=30), AppointmentStatus.cancelled)
    nearest = visit(midnight + timedelta(hours=1), AppointmentStatus.requested)
    visit(midnight + timedelta(hours=2), AppointmentStatus.confirmed)
    visit(midnight + timedelta(days=1), AppointmentStatus.requested, foreign)

    def recipe(days: int, duration: int) -> Prescription:
        row = Prescription(
            appointment=completed,
            drug="Капли",
            dosage="2 капли",
            times=[time(8)],
            duration_days=duration,
            start_date=midnight.date() + timedelta(days=days),
        )
        db.add(row)
        db.flush()
        return row

    expired = recipe(-4, 2)
    course = recipe(-2, 4)
    final_day = recipe(-1, 2)
    future = recipe(1, 1)

    def task(
        at: datetime, state: ReminderStatus, rx: Prescription | None = None, animal: Pet = pet
    ) -> Reminder:
        row = Reminder(
            pet_id=animal.id,
            source=ReminderSource.prescription if rx is not None else ReminderSource.custom,
            prescription_id=rx.id if rx is not None else None,
            title="Уход",
            due_at=at,
            status=state,
            done_at=midnight if state != ReminderStatus.pending else None,
        )
        db.add(row)
        db.flush()
        return row

    task(midnight - timedelta(days=2), ReminderStatus.done, course)
    task(midnight - timedelta(days=1), ReminderStatus.skipped, course)
    overdue = task(midnight - timedelta(hours=1), ReminderStatus.pending, course)
    today = task(midnight + timedelta(hours=8), ReminderStatus.pending, course)
    task(midnight + timedelta(days=1, hours=8), ReminderStatus.pending, course)
    task(midnight, ReminderStatus.pending, animal=foreign)

    url = "/api/home/summary"
    progress_url = f"/api/prescriptions/{course.id}/progress"
    headers = auth_headers(owner)
    other_headers = auth_headers(other)
    clinic_headers = auth_headers(clinic_user)
    assert client.get(url).status_code == 401
    assert client.get(url, headers=clinic_headers).status_code == 403
    assert client.get(progress_url, headers=clinic_headers).status_code == 403
    assert client.get(progress_url, headers=other_headers).status_code == 404
    assert client.get("/api/prescriptions/999999/progress", headers=headers).status_code == 404
    for params in ({}, {"pet_id": "abc"}):
        assert client.get(url, headers=headers, params=params).status_code == 422
    assert client.get(url, headers=headers, params={"pet_id": foreign.id}).status_code == 404

    def summary() -> dict:
        response = client.get(url, headers=headers, params={"pet_id": pet.id})
        assert response.status_code == 200, response.text
        return response.json()

    def progress() -> dict:
        response = client.get(progress_url, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    home = summary()
    assert home["pet"]["care_status"] == "treatment"
    assert home["pet"]["care_status_clinic"] == {"id": clinic.id, "name": clinic.name}
    assert [row["id"] for row in home["today"]] == [overdue.id, today.id]
    assert [row["is_overdue"] for row in home["today"]] == [True, False]
    assert home["next_appointment"]["id"] == nearest.id
    assert [row["prescription_id"] for row in home["active_courses"]] == [
        future.id,
        final_day.id,
        course.id,
    ]
    assert home["active_courses"][0]["total"] == home["active_courses"][1]["total"] == 0
    assert home["active_courses"][-1] == {
        "prescription_id": course.id,
        "drug": "Капли",
        "dosage": "2 капли",
        "total": 5,
        "done": 1,
        "skipped": 1,
    }
    assert progress() == {
        "prescription_id": course.id,
        "total": 5,
        "done": 1,
        "skipped": 1,
        "pending": 3,
    }
    assert (
        client.get(f"/api/prescriptions/{expired.id}/progress", headers=headers).json()["total"]
        == 0
    )
    assert client.post(f"/api/reminders/{today.id}/done", headers=headers).status_code == 200
    assert progress()["done"] == 2

    archived = client.post(f"/api/pets/{pet.id}/archive", headers=headers)
    assert archived.status_code == 200 and archived.json()["deleted_reminders"] == 2
    assert progress() == {
        "prescription_id": course.id,
        "total": 3,
        "done": 2,
        "skipped": 1,
        "pending": 0,
    }
    archived_home = summary()
    assert archived_home["today"] == [] and archived_home["next_appointment"] is None
    assert archived_home["active_courses"][-1]["total"] == 3
