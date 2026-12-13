from collections.abc import Callable
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import AppointmentReason, AppointmentStatus, CancelledBy, CareStatus
from app.models.pet import Pet
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC, URL


def test_archive_clinic_cancels_future_active_appointments(
    client: TestClient, db: Session, make_user: Callable[..., User]
) -> None:
    admin = auth_headers(make_user(UserRole.admin))
    owner = make_user()
    other_owner = make_user()
    clinic = Clinic(**CLINIC, account=make_user(UserRole.clinic))
    other_clinic = Clinic(**{**CLINIC, "name": "Другая клиника"})
    vet = Vet(clinic=clinic, full_name="Петров П.П.")
    other_vet = Vet(clinic=other_clinic, full_name="Иванов И.И.")
    pet = Pet(owner=owner, name="Кот", species="cat")
    other_pet = Pet(owner=other_owner, name="Пёс", species="dog")
    db.add_all([vet, other_vet, pet, other_pet])
    db.flush()
    path = f"{URL}/{clinic.id}"
    now = datetime(2026, 12, 9, 10, tzinfo=ZoneInfo("Europe/Moscow"))

    def add_appointment(
        doctor: Vet, animal: Pet, hours: int, state: AppointmentStatus
    ) -> Appointment:
        row = Appointment(
            clinic_id=doctor.clinic_id,
            vet_id=doctor.id,
            pet_id=animal.id,
            slot_start=now + timedelta(hours=hours),
            reason=AppointmentReason.checkup,
            status=state,
        )
        if state == AppointmentStatus.completed:
            row.completed_at = now
            row.conclusion = "Осмотр завершён"
            row.care_status = CareStatus.routine
        if state == AppointmentStatus.cancelled:
            row.cancelled_by = CancelledBy.owner
            row.cancelled_at = now - timedelta(hours=1)
        db.add(row)
        db.flush()
        return row

    requested = add_appointment(vet, pet, 1, AppointmentStatus.requested)
    confirmed = add_appointment(vet, other_pet, 2, AppointmentStatus.confirmed)
    started = add_appointment(vet, pet, 0, AppointmentStatus.confirmed)
    past = add_appointment(vet, pet, -1, AppointmentStatus.requested)
    completed = add_appointment(vet, pet, -2, AppointmentStatus.completed)
    cancelled = add_appointment(vet, pet, 3, AppointmentStatus.cancelled)
    foreign = add_appointment(other_vet, pet, 1, AppointmentStatus.requested)

    with patch("app.services.clinics.datetime") as clock:
        clock.now.return_value = now
        before = client.get(path, headers=admin)
        assert before.json()["future_appointments_count"] == 2
        listing = client.get(URL, headers=admin).json()
        assert {item["id"]: item["future_appointments_count"] for item in listing} == {
            clinic.id: 2,
            other_clinic.id: 1,
        }
        archived = client.post(path + "/archive", headers=admin)
        assert archived.status_code == 200, archived.text
        assert archived.json()["cancelled_appointments"] == 2
        assert archived.json()["clinic"]["future_appointments_count"] == 0
        assert archived.json()["clinic"]["account"]["is_active"] is False
        assert client.post(path + "/archive", headers=admin).json()["cancelled_appointments"] == 0
        restored = client.post(path + "/restore", headers=admin).json()
        assert restored["account"]["is_active"] is True
        assert restored["future_appointments_count"] == 0

    db.expire_all()
    for row in (requested, confirmed):
        assert row.status == AppointmentStatus.cancelled
        assert row.cancelled_by == CancelledBy.system
        assert row.cancelled_at == now
        assert row.clinic_comment is None
    assert started.status == AppointmentStatus.confirmed
    assert past.status == foreign.status == AppointmentStatus.requested
    assert completed.status == AppointmentStatus.completed
    assert cancelled.cancelled_by == CancelledBy.owner

    for recipient, row, name, when in (
        (owner, requested, "Кот", "11:00"),
        (other_owner, confirmed, "Пёс", "12:00"),
    ):
        notifications = client.get("/api/notifications", headers=auth_headers(recipient)).json()
        assert notifications["unread_count"] == 1
        [item] = notifications["items"]
        assert item["type"] == "appointment_cancelled_clinic_unavailable"
        assert item["link"] == f"/appointments/{row.id}"
        assert item["text"] == (
            f"Запись отменена — клиника «ВетДоктор» больше не принимает: {name}, 9 декабря в {when}"
        )
