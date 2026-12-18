from collections.abc import Callable
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import (
    AppointmentReason,
    AppointmentStatus,
    CareStatus,
    ConditionKind,
    DataSource,
)
from app.models.health import Observation, PetCondition, Vaccination
from app.models.pet import Pet
from app.models.prescription import Prescription
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC


def test_clinic_pet_card_access_and_history(
    client: TestClient, db: Session, make_user: Callable[..., User]
) -> None:
    owner = make_user()
    clinic_user = make_user(UserRole.clinic)
    other_user = make_user(UserRole.clinic)
    clinic = Clinic(**CLINIC, account=clinic_user)
    other_clinic = Clinic(**{**CLINIC, "name": "Другая клиника"}, account=other_user)
    vet = Vet(clinic=clinic, full_name="Петров П.П.")
    other_vet = Vet(clinic=other_clinic, full_name="Иванов И.И.")
    pet = Pet(owner=owner, name="Кот", species="cat")
    db.add_all([pet, vet, other_vet])
    db.flush()
    path = f"/api/clinic/pets/{pet.id}"
    observations = path + "/observations"
    headers = auth_headers(clinic_user)
    foreign = auth_headers(other_user)
    moscow = ZoneInfo("Europe/Moscow")
    visit_time = datetime(2026, 12, 8, 11, tzinfo=moscow)

    def visit(doctor: Vet, day: int, state: AppointmentStatus) -> Appointment:
        row = Appointment(
            pet_id=pet.id,
            clinic_id=doctor.clinic_id,
            vet_id=doctor.id,
            slot_start=visit_time.replace(day=day),
            reason=AppointmentReason.checkup,
            status=state,
        )
        return row

    for url in (path, observations):
        assert client.get(url).status_code == 401
        assert client.get(url, headers=auth_headers(owner)).status_code == 403
        assert client.get(url, headers=headers).status_code == 404

    requested = visit(vet, 10, AppointmentStatus.requested)
    db.add(requested)
    db.flush()
    assert client.get(path, headers=headers).status_code == 200
    assert client.get(observations, headers=headers).status_code == 200
    assert client.get(path, headers=foreign).status_code == 404
    assert client.get(observations, headers=foreign).status_code == 404
    cancel = client.post(
        f"/api/clinic/appointments/{requested.id}/cancel",
        headers=headers,
        json={"comment": "Отмена"},
    )
    assert cancel.status_code == 200
    assert client.get(path, headers=headers).status_code == 404
    assert client.get(observations, headers=headers).status_code == 404

    completed = visit(vet, 8, AppointmentStatus.completed)
    completed.completed_at = visit_time
    completed.conclusion = "Осмотр завершён"
    completed.care_status = CareStatus.routine
    other_visit = visit(other_vet, 9, AppointmentStatus.confirmed)
    db.add_all([completed, other_visit])
    pet.archived_at = visit_time
    db.flush()
    db.add_all(
        [
            Prescription(
                appointment=completed,
                drug="Препарат",
                dosage="1 таблетка",
                times=[time(9), time(21, 30)],
                duration_days=3,
                start_date=visit_time.date(),
            ),
            PetCondition(pet_id=pet.id, kind=ConditionKind.chronic, title="Активная"),
            PetCondition(
                pet_id=pet.id, kind=ConditionKind.allergy, title="Архив", archived_at=visit_time
            ),
            Vaccination(pet_id=pet.id, name="Из ветпаспорта", date=date(2026, 9, 1)),
            Vaccination(
                pet_id=pet.id,
                appointment_id=completed.id,
                source=DataSource.clinic,
                name="На приёме",
                date=visit_time.date(),
            ),
        ]
    )
    for day, note in [(1, "Раньше"), (8, "Утро"), (8, "Вечер"), (9, "Позже")]:
        db.add(Observation(pet_id=pet.id, date=date(2026, 12, day), note=note))
        db.flush()

    response = client.get(path, headers=headers)
    assert response.status_code == 200, response.text
    card = response.json()
    assert card["pet"]["id"] == pet.id and card["pet"]["archived_at"] is not None
    assert [row["title"] for row in card["conditions"]] == ["Активная"]
    assert [row["name"] for row in card["vaccinations"]] == ["На приёме", "Из ветпаспорта"]
    assert [row["id"] for row in card["appointments"]] == [requested.id, completed.id]
    outcome = card["appointments"][1]["outcome"]
    assert outcome["conclusion"] == "Осмотр завершён"
    assert outcome["prescriptions"][0]["times"] == ["09:00", "21:30"]
    assert [row["id"] for row in outcome["vaccinations"]] == [card["vaccinations"][0]["id"]]
    other_card = client.get(path, headers=foreign)
    assert other_card.status_code == 200
    assert [row["id"] for row in other_card.json()["appointments"]] == [other_visit.id]

    period = {"date_from": "2026-12-08", "date_to": "2026-12-08"}
    diary = client.get(observations, headers=headers, params=period)
    assert diary.status_code == 200
    assert [row["note"] for row in diary.json()] == ["Вечер", "Утро"]
    invalid = client.get(
        observations, headers=headers, params={**period, "date_from": "2026-12-09"}
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["query", "date_to"]
