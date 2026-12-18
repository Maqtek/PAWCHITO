from collections.abc import Callable
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Clinic, Pet, User, UserRole, Vet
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
    clinics = client.get("/api/clinics", headers=owner)
    assert clinics.status_code == 200
    [chosen_clinic] = clinics.json()
    clinic_path = f"/api/clinics/{chosen_clinic['id']}"
    vets = client.get(f"{clinic_path}/vets", headers=owner)
    assert vets.status_code == 200
    [chosen_vet] = vets.json()
    slots = f"{clinic_path}/vets/{chosen_vet['id']}/slots"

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
        "vet_id": chosen_vet["id"],
        "slot_start": datetime.fromisoformat(starts[0]).astimezone(UTC).isoformat(),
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


def test_booking_catalog_filters_clinics_and_vets(
    client: TestClient, db: Session, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = auth_headers(make_user())
    clinic_user = make_user(UserRole.clinic)
    now = datetime(2026, 12, 9, 9, tzinfo=ZoneInfo("Europe/Moscow"))
    selected = Clinic(
        **{**CLINIC, "name": "Бета"}, account=clinic_user, latitude=55.751244, longitude=37.618423
    )
    empty = Clinic(**{**CLINIC, "name": "Альфа"})
    hidden = Clinic(**{**CLINIC, "name": "Архив"}, archived_at=now)
    db.add_all(
        [
            empty,
            Vet(clinic=selected, full_name="Яковлев"),
            Vet(clinic=selected, full_name="Иванов"),
            Vet(clinic=selected, full_name="Петров", on_vacation=True),
            Vet(clinic=selected, full_name="Сидоров", archived_at=now),
            Vet(clinic=hidden, full_name="Козлов"),
        ]
    )
    db.flush()

    card_url = f"/api/clinics/{selected.id}"
    for url in ("/api/clinics", card_url, f"{card_url}/vets"):
        assert client.get(url).status_code == 401
        assert client.get(url, headers=auth_headers(clinic_user)).status_code == 403
    assert client.get(card_url, headers=auth_headers(make_user(UserRole.admin))).status_code == 403

    clinics = client.get("/api/clinics", headers=owner).json()
    assert [row["id"] for row in clinics] == [empty.id, selected.id]
    assert set(clinics[0]) == {
        "id",
        "name",
        "address",
        "phone",
        "opens_at",
        "closes_at",
        "work_days",
        "location",
    }
    # раздел «Клиники» ставит на карту только клиники с точкой (Р-67)
    assert clinics[0]["location"] is None
    assert clinics[1]["location"] == {"lat": 55.751244, "lng": 37.618423}
    assert len(clinics[0]["opens_at"]) == len(clinics[0]["closes_at"]) == 5

    for clinic in clinics:
        card = client.get(f"/api/clinics/{clinic['id']}", headers=owner)
        assert card.status_code == 200
        assert card.json() == clinic

    vets = client.get(f"/api/clinics/{selected.id}/vets", headers=owner).json()
    assert [row["full_name"] for row in vets] == ["Иванов", "Яковлев"]
    foreign_slots = f"/api/clinics/{empty.id}/vets/{vets[0]['id']}/slots"
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    assert (
        client.get(
            foreign_slots, headers=owner, params={"date": now.date().isoformat()}
        ).status_code
        == 404
    )
    card_vets = client.get(f"{card_url}/vets", headers=owner, params={"include_on_vacation": True})
    assert card_vets.status_code == 200
    assert [(row["full_name"], row["on_vacation"]) for row in card_vets.json()] == [
        ("Иванов", False),
        ("Петров", True),
        ("Яковлев", False),
    ]
    assert client.get(f"/api/clinics/{empty.id}/vets", headers=owner).json() == []
    for clinic_id in (hidden.id, 999999):
        assert client.get(f"/api/clinics/{clinic_id}", headers=owner).status_code == 404
        assert client.get(f"/api/clinics/{clinic_id}/vets", headers=owner).status_code == 404


@pytest.mark.parametrize("unavailable", ["vacation", "archived"])
def test_cannot_book_previously_available_vet(
    client: TestClient,
    db: Session,
    make_user: Callable[..., User],
    monkeypatch: pytest.MonkeyPatch,
    unavailable: str,
) -> None:
    now = datetime(2026, 12, 9, 9, tzinfo=ZoneInfo("Europe/Moscow"))
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    owner = auth_headers(make_user())
    pet = client.post("/api/pets", headers=owner, json={"name": "Кот", "species": "cat"}).json()
    clinic = Clinic(**{**CLINIC, "opens_at": time(9), "closes_at": time(20)})
    vet = Vet(clinic=clinic, full_name="Петров")
    db.add(vet)
    db.flush()

    # Владелец успел выбрать свободный слот до изменения статуса врача.
    slots_url = f"/api/clinics/{vet.clinic_id}/vets/{vet.id}/slots"
    params = {"date": now.date().isoformat()}
    slots = client.get(slots_url, headers=owner, params=params)
    assert slots.status_code == 200
    body = {
        "pet_id": pet["id"],
        "vet_id": vet.id,
        "slot_start": slots.json()[0]["slot_start"],
        "reason": "checkup",
    }

    if unavailable == "vacation":
        vet.on_vacation = True
    else:
        vet.archived_at = now
    db.flush()

    assert client.get(slots_url, headers=owner, params=params).status_code == 404
    response = client.post("/api/appointments", headers=owner, json=body)
    assert response.status_code == 422, response.text
    assert response.json()["detail"][0]["loc"] == ["body", "vet_id"]
    assert db.scalar(select(Appointment.id).where(Appointment.vet_id == vet.id)) is None


@pytest.mark.parametrize(
    ("slot", "state", "field"),
    [
        ("2026-12-09T09:30:00+03:00", "active", "slot_start"),
        ("2026-12-09T10:00:00+03:00", "active", "slot_start"),
        ("2026-12-09T10:15:00+03:00", "active", "slot_start"),
        ("2026-12-10T08:30:00+03:00", "active", "slot_start"),
        ("2026-12-10T20:00:00+03:00", "active", "slot_start"),
        ("2026-12-10T19:30:00+03:00", "active", None),
        ("2026-12-13T10:00:00+03:00", "active", "slot_start"),
        ("2027-01-09T10:00:00+03:00", "active", "slot_start"),
        ("2026-12-10T10:00:00", "active", "slot_start"),
        ("2026-12-10T10:00:00+03:00", "hidden_clinic", "vet_id"),
        ("2026-12-10T10:00:00+03:00", "archived_pet", "pet_id"),
        ("2026-12-10T10:00:00+03:00", "missing_vet", "vet_id"),
    ],
)
def test_direct_booking_limits(
    client: TestClient,
    db: Session,
    make_user: Callable[..., User],
    monkeypatch: pytest.MonkeyPatch,
    slot: str,
    state: str,
    field: str | None,
) -> None:
    now = datetime(2026, 12, 9, 10, tzinfo=ZoneInfo("Europe/Moscow"))
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    owner = make_user()
    pet = Pet(
        owner=owner,
        name="Барсик",
        species="cat",
        archived_at=now if state == "archived_pet" else None,
    )
    clinic = Clinic(
        **{**CLINIC, "opens_at": time(9), "closes_at": time(20)},
        archived_at=now if state == "hidden_clinic" else None,
    )
    vet = Vet(clinic=clinic, full_name="Иванов")
    db.add_all([pet, vet])
    db.flush()
    response = client.post(
        "/api/appointments",
        headers=auth_headers(owner),
        json={
            "pet_id": pet.id,
            "vet_id": -1 if state == "missing_vet" else vet.id,
            "slot_start": slot,
            "reason": "checkup",
        },
    )
    if field is None:
        assert response.status_code == 201, response.text
        assert response.json()["slot_start"] == slot
    else:
        assert response.status_code == 422, response.text
        assert response.json()["detail"][0]["loc"] == ["body", field]
        assert db.scalar(select(Appointment.id)) is None
