from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import AppointmentReason, AppointmentStatus, CareStatus, ReminderSource
from app.models.health import Observation, Vaccination
from app.models.pet import Pet
from app.models.prescription import Prescription
from app.models.reminder import Reminder
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC


def test_timeline_preserves_days_and_limits_data_to_owned_pet(
    client: TestClient, db: Session, make_user: Callable[..., User]
) -> None:
    owner, other = make_user(), make_user()
    slot = datetime(2026, 12, 8, 21, 30, tzinfo=UTC)
    day = date(2026, 12, 9)
    yesterday = day - timedelta(days=1)
    pet = Pet(owner=owner, name="Кот", species="cat", archived_at=slot)
    foreign = Pet(owner=other, name="Чужой", species="cat")
    vet = Vet(clinic=Clinic(**CLINIC), full_name="Петров")
    db.add_all([pet, foreign, vet])
    db.flush()
    completed = Appointment(
        pet_id=pet.id,
        clinic_id=vet.clinic_id,
        vet_id=vet.id,
        slot_start=slot,
        reason=AppointmentReason.checkup,
        status=AppointmentStatus.completed,
        completed_at=slot + timedelta(minutes=25),
        conclusion="Осмотр завершён",
        care_status=CareStatus.routine,
    )
    requested = Appointment(
        pet_id=pet.id,
        clinic_id=vet.clinic_id,
        vet_id=vet.id,
        slot_start=slot + timedelta(hours=1),
        reason=AppointmentReason.checkup,
    )
    recipe = Prescription(
        appointment=completed,
        drug="Капли",
        dosage="2 капли",
        times=[time(8, 15)],
        duration_days=2,
        start_date=day,
    )
    vaccine = Vaccination(pet_id=pet.id, name="Рабис", date=day)
    old = Observation(pet_id=pet.id, date=yesterday, note="Вчера")
    morning = Observation(pet_id=pet.id, date=day, note="Утро")
    evening = Observation(pet_id=pet.id, date=day, note="Вечер")
    db.add_all(
        [
            recipe,
            requested,
            vaccine,
            old,
            morning,
            evening,
            Observation(pet_id=foreign.id, date=day, note="Чужое наблюдение"),
            Reminder(
                pet_id=pet.id, title="Отдельное дело", due_at=slot, source=ReminderSource.custom
            ),
        ]
    )
    db.flush()

    url = f"/api/pets/{pet.id}/timeline"
    headers = auth_headers(owner)
    assert client.get(url).status_code == 401
    assert client.get(url, headers=auth_headers(make_user(UserRole.clinic))).status_code == 403
    assert client.get(url, headers=auth_headers(other)).status_code == 404
    assert client.get(f"/api/pets/{foreign.id}/timeline", headers=headers).status_code == 404
    for field, value in (("before", "2026-12-9"), ("limit", 0), ("limit", 101)):
        invalid = client.get(url, headers=headers, params={field: value})
        assert invalid.status_code == 422
        assert invalid.json()["detail"][0]["loc"] == ["query", field]

    first = client.get(url, headers=headers, params={"limit": 1})
    assert first.status_code == 200, first.text
    first_page = first.json()
    assert {item["date"] for item in first_page} == {day.isoformat()}
    assert [(item["type"], item["data"]["id"]) for item in first_page] == [
        ("appointment", completed.id),
        ("prescription", recipe.id),
        ("vaccination", vaccine.id),
        ("observation", evening.id),
        ("observation", morning.id),
    ]
    assert first_page[0]["data"]["outcome"]["prescriptions"] == [first_page[1]["data"]]
    assert first_page[1]["data"]["times"] == ["08:15"]

    next_page = client.get(url, headers=headers, params={"before": first_page[-1]["date"]})
    assert next_page.status_code == 200
    assert next_page.json() == [
        {
            "type": "observation",
            "date": yesterday.isoformat(),
            "data": {
                "id": old.id,
                "pet_id": pet.id,
                "date": yesterday.isoformat(),
                "weight": None,
                "appetite": None,
                "energy": None,
                "symptoms": None,
                "note": "Вчера",
                "source": "owner",
            },
        }
    ]
    assert client.get(url, headers=headers, params={"before": yesterday.isoformat()}).json() == []
