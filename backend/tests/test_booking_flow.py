from collections.abc import Callable
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import AppointmentStatus, NotificationType
from app.models.notification import Notification
from app.routers.deps import get_booking_now
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC


def test_slots_booking_cancel_archive(
    client: TestClient, db: Session, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2026, 12, 9, 9, tzinfo=ZoneInfo("Europe/Moscow"))
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    owner = auth_headers(make_user())
    other = auth_headers(make_user())
    clinic = Clinic(
        **{**CLINIC, "opens_at": time(9), "closes_at": time(20)}, account=make_user(UserRole.clinic)
    )
    vet = Vet(clinic=clinic, full_name="Петров П.П.")
    db.add(vet)
    db.flush()
    pet = client.post("/api/pets", headers=owner, json={"name": "Кот", "species": "cat"}).json()
    path = f"/api/pets/{pet['id']}"
    slots = f"/api/clinics/{clinic.id}/vets/{vet.id}/slots"

    def available(day: str) -> list[str]:
        response = client.get(slots, headers=owner, params={"date": day})
        assert response.status_code == 200, response.text
        return [s["slot_start"] for s in response.json()]

    assert not available("2026-12-13")
    assert available("2027-01-08")
    assert client.get(slots, headers=owner, params={"date": "2027-01-09"}).status_code == 422
    starts = available("2026-12-09")
    assert starts[0].endswith("09:30:00+03:00")
    body = {
        "pet_id": pet["id"],
        "vet_id": vet.id,
        "slot_start": "2026-12-09T06:30:00Z",
        "reason": "checkup",
    }
    assert client.post("/api/appointments", headers=other, json=body).status_code == 422
    created = client.post("/api/appointments", headers=owner, json=body)
    assert created.status_code == 201, created.text
    visit = created.json()
    assert visit["slot_start"] == starts[0] and visit["status"] == "requested"
    assert starts[0] not in available("2026-12-09")
    assert client.post("/api/appointments", headers=owner, json=body).status_code == 409
    url = f"/api/appointments/{visit['id']}"
    assert client.get(url, headers=other).status_code == 404
    assert client.post(url + "/cancel", headers=other).status_code == 404
    assert client.get(url, headers=owner).json() == visit
    assert client.post(url + "/cancel", headers=owner).json()["cancelled_by"] == "owner"
    assert starts[0] in available("2026-12-09")
    assert client.post(url + "/cancel", headers=owner).status_code == 409
    second = client.post("/api/appointments", headers=owner, json=body).json()
    past = Appointment(
        pet_id=pet["id"],
        vet_id=vet.id,
        clinic_id=clinic.id,
        slot_start=now,
        reason="checkup",
        status=AppointmentStatus.confirmed,
    )
    db.add(past)
    db.flush()
    assert client.post(f"/api/appointments/{past.id}/cancel", headers=owner).status_code == 409
    assert client.post(path + "/archive", headers=owner).json()["cancelled_appointments"] == 1
    assert client.post(path + "/archive", headers=owner).json()["cancelled_appointments"] == 0
    assert (
        client.get(f"/api/appointments/{second['id']}", headers=owner).json()["cancelled_by"]
        == "system"
    )
    assert client.get(f"/api/appointments/{past.id}", headers=owner).json()["status"] == "confirmed"
    assert (
        len(
            client.get(path + "/appointments", headers=owner, params={"status": "cancelled"}).json()
        )
        == 2
    )
    assert starts[0] in available("2026-12-09")
    notices = db.scalars(
        select(Notification).where(Notification.user_id == clinic.user_id).order_by(Notification.id)
    ).all()
    assert notices[0].text == "Новая заявка: Кот, 9 декабря в 09:30, врач Петров П.П."
    assert [n.type for n in notices] == [
        NotificationType.appointment_requested,
        NotificationType.appointment_cancelled_by_owner,
        NotificationType.appointment_requested,
        NotificationType.appointment_cancelled_pet_archived,
    ]
