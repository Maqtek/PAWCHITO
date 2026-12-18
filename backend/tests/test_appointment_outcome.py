from collections.abc import Callable
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import (
    AppointmentReason,
    AppointmentStatus,
    EventCategory,
    NotificationType,
    ReminderSource,
    ReminderStatus,
)
from app.models.health import Observation, PetCondition, Vaccination
from app.models.notification import Notification
from app.models.pet import Pet
from app.models.prescription import Prescription
from app.models.reminder import Reminder
from app.routers.deps import get_booking_now
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC


def test_outcome_persists_atomically_and_is_visible_in_history(
    client: TestClient, db: Session, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2026, 12, 9, 12, tzinfo=ZoneInfo("Europe/Moscow"))
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    owner = make_user()
    clinic_user = make_user(UserRole.clinic)
    other_user = make_user(UserRole.clinic)
    clinic = Clinic(**CLINIC, account=clinic_user)
    other_clinic = Clinic(**{**CLINIC, "name": "Другая клиника"}, account=other_user)
    vet = Vet(clinic=clinic, full_name="Петров")
    pet = Pet(owner=owner, name="Кот", species="cat")
    db.add_all([vet, pet, other_clinic])
    db.flush()

    def appointment(hour: int, state: AppointmentStatus) -> Appointment:
        row = Appointment(
            clinic_id=clinic.id,
            pet_id=pet.id,
            vet_id=vet.id,
            slot_start=now.replace(hour=hour),
            reason=AppointmentReason.checkup,
            status=state,
        )
        db.add(row)
        db.flush()
        return row

    row = appointment(9, AppointmentStatus.confirmed)
    future = appointment(13, AppointmentStatus.confirmed)
    requested = appointment(8, AppointmentStatus.requested)
    url = f"/api/clinic/appointments/{row.id}/outcome"
    clinic_headers = auth_headers(clinic_user)
    owner_headers = auth_headers(owner)
    prescription = {
        "drug": "А" * 100,
        "dosage": "Б" * 100,
        "times": ["21:30", "12:00"],
        "duration_days": 2,
    }
    body = {
        "conclusion": "  Осмотр\nзавершён  ",
        "recommendations": " ",
        "care_status": "treatment",
        "prescriptions": [
            prescription,
            {
                "drug": "Капли",
                "dosage": "2 капли",
                "times": ["12:00"],
                "duration_days": 2,
                "start_date": "2026-12-10",
            },
        ],
        "vaccinations": [{"name": "Рабис", "date": "2026-12-09", "next_date": "2027-12-09"}],
        "conditions": [{"kind": "chronic", "title": "Отит"}],
        "pet_update": {"breed": "Сибирская", "weight": 4.25},
    }
    assert client.post(url, json={}).status_code == 401
    assert client.post(url, headers=owner_headers, json={}).status_code == 403
    assert client.post(url, headers=auth_headers(other_user), json={}).status_code == 422
    assert client.post(url, headers=auth_headers(other_user), json=body).status_code == 404
    for target in (future, requested):
        wrong_status = client.post(
            f"/api/clinic/appointments/{target.id}/outcome", json=body, headers=clinic_headers
        )
        assert wrong_status.status_code == 409

    for changes, location in (
        (
            {"prescriptions": [{**prescription, "times": ["12:00", "12:00"]}]},
            ["prescriptions", 0, "times"],
        ),
        (
            {"prescriptions": [{**prescription, "start_date": "2027-01-09"}]},
            ["prescriptions", 0, "start_date"],
        ),
        ({"vaccinations": [{"name": "Рабис", "date": "2026-12-08"}]}, ["vaccinations", 0, "date"]),
        ({"pet_update": {"weight": 4.251}}, ["pet_update", "weight"]),
    ):
        invalid = client.post(url, headers=clinic_headers, json={**body, **changes})
        assert invalid.status_code == 422, invalid.text
        assert invalid.json()["detail"][0]["loc"] == ["body", *location]

    with patch(
        "app.services.outcome.notify_outcome", side_effect=RuntimeError("test rollback")
    ) as notify:
        failure = client.post(url, headers=clinic_headers, json=body)
    assert failure.status_code == 500, failure.text
    notify.assert_called_once()
    db.refresh(row)
    db.refresh(pet)
    assert row.status == AppointmentStatus.confirmed
    assert pet.breed is None and pet.care_status is None
    assert not db.scalars(select(Prescription)).all()
    assert not db.scalars(select(Reminder)).all()
    assert not db.scalars(select(Vaccination)).all()
    assert not db.scalars(select(PetCondition)).all()
    assert not db.scalars(select(Observation)).all()

    detail_url = f"/api/appointments/{row.id}"
    assert client.get(detail_url, headers=owner_headers).json()["outcome"] is None
    response = client.post(url, headers=clinic_headers, json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["created_reminders"] == 5
    saved = result["appointment"]
    assert saved["status"] == "completed"
    outcome = saved["outcome"]
    assert outcome["conclusion"] == "Осмотр\nзавершён"
    assert outcome["recommendations"] is None and outcome["care_status"] == "treatment"
    first, second = outcome["prescriptions"]
    assert first["times"] == ["12:00", "21:30"]
    assert first["start_date"] == "2026-12-09"
    assert second["start_date"] == "2026-12-10"
    assert outcome["vaccinations"][0]["source"] == "clinic"
    assert outcome["vaccinations"][0]["appointment_id"] == row.id
    assert client.get(detail_url, headers=owner_headers).json() == saved
    history = client.get(
        f"/api/pets/{pet.id}/appointments", headers=owner_headers, params={"status": "completed"}
    )
    assert history.json() == [saved]
    assert client.post(url, headers=clinic_headers, json=body).status_code == 409

    reminders = db.scalars(select(Reminder).order_by(Reminder.due_at)).all()
    assert len(reminders) == 5
    assert [
        item.due_at.strftime("%d %H:%M")
        for item in reminders
        if item.prescription_id == first["id"]
    ] == [
        "09 21:30",
        "10 12:00",
        "10 21:30",
    ]
    assert [
        item.due_at.strftime("%d %H:%M")
        for item in reminders
        if item.prescription_id == second["id"]
    ] == [
        "10 12:00",
        "11 12:00",
    ]
    assert {item.title for item in reminders} == {"А" * 100 + ", " + "Б" * 100, "Капли, 2 капли"}
    for item in reminders:
        assert item.pet_id == pet.id
        assert item.source == ReminderSource.prescription
        assert item.category == EventCategory.treatment
        assert item.status == ReminderStatus.pending
        assert item.repeat_interval_days is None and item.series_id is None
    observation = db.scalars(select(Observation)).one()
    assert observation.date == now.date() and observation.source == "clinic"
    assert db.scalars(select(PetCondition)).one().source == "clinic"
    assert pet.care_status == "treatment" and pet.care_status_clinic_id == clinic.id
    # Статус ухода с клиникой отдаётся и владельцу, и клинике (Р-57).
    clinic_ref = {"id": clinic.id, "name": clinic.name}
    pets = client.get("/api/pets", headers=owner_headers)
    assert pets.status_code == 200 and pets.json()[0]["care_status_clinic"] == clinic_ref
    card = client.get(f"/api/clinic/pets/{pet.id}", headers=clinic_headers)
    assert card.status_code == 200 and card.json()["pet"]["care_status_clinic"] == clinic_ref
    notices = db.scalars(select(Notification).order_by(Notification.id)).all()
    assert [(n.user_id, n.type) for n in notices] == [
        (owner.id, NotificationType.outcome_added),
        (owner.id, NotificationType.pet_updated_by_clinic),
    ]
