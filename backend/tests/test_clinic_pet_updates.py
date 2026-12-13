from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import AppointmentReason, AppointmentStatus, CareStatus
from app.models.pet import Pet
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC


def test_clinic_pet_updates_require_own_completed_visit(
    client: TestClient, db: Session, make_user: Callable[..., User]
) -> None:
    owner = make_user()
    clinic_user = make_user(UserRole.clinic)
    other_user = make_user(UserRole.clinic)
    clinic = Clinic(**CLINIC, account=clinic_user)
    other_clinic = Clinic(**{**CLINIC, "name": "Другая клиника"}, account=other_user)
    vet = Vet(clinic=clinic, full_name="Петров")
    other_vet = Vet(clinic=other_clinic, full_name="Иванов")
    when = datetime(2026, 12, 8, 10, tzinfo=ZoneInfo("Europe/Moscow"))
    pet = Pet(owner=owner, name="Кот", species="cat", breed="Персидская", archived_at=when)
    db.add_all([pet, vet, other_vet])
    db.flush()

    def add_visit(doctor: Vet, state: AppointmentStatus) -> Appointment:
        row = Appointment(
            clinic_id=doctor.clinic_id,
            vet_id=doctor.id,
            pet_id=pet.id,
            slot_start=when,
            reason=AppointmentReason.checkup,
            status=state,
        )
        if state == AppointmentStatus.completed:
            row.completed_at = when
            row.conclusion = "Осмотр завершён"
            row.care_status = CareStatus.routine
        db.add(row)
        db.flush()
        return row

    row = add_visit(vet, AppointmentStatus.confirmed)
    add_visit(other_vet, AppointmentStatus.completed)
    path = f"/api/clinic/pets/{pet.id}"
    clinic_headers = auth_headers(clinic_user)
    owner_headers = auth_headers(owner)
    weight = {"date": "2026-12-08", "weight": 4.25, "source": "owner"}
    condition = {"kind": "allergy", "title": " Аллергия ", "source": "owner"}
    assert client.patch(path, json={}).status_code == 401
    assert client.patch(path, headers=owner_headers, json={"sex": None}).status_code == 403
    assert client.patch(path, headers=clinic_headers, json={"sex": None}).status_code == 422
    for method, url, data in (
        ("PATCH", path, {"breed": None}),
        ("POST", path + "/weight", weight),
        ("POST", path + "/conditions", condition),
    ):
        forbidden = client.request(method, url, headers=clinic_headers, json=data)
        assert forbidden.status_code == 403
        assert forbidden.json()["detail"] == "Нет завершённого приёма"
        no_link = client.request(
            method,
            url.replace(path, "/api/clinic/pets/999999"),
            headers=clinic_headers,
            json=data,
        )
        assert no_link.status_code == 404

    row.status = AppointmentStatus.completed
    row.completed_at = when
    row.conclusion = "Осмотр завершён"
    row.care_status = CareStatus.routine
    db.flush()
    updated = client.patch(
        path,
        headers=clinic_headers,
        json={
            "breed": " ",
            "birth_date": "2022-05-01",
            "sex": "male",
            "name": "Другая кличка",
            "species": "dog",
            "care_status": "treatment",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["breed"] is None
    assert updated.json()["birth_date"] == "2022-05-01"
    assert updated.json()["sex"] == "male"
    assert updated.json()["name"] == "Кот" and updated.json()["species"] == "cat"
    assert updated.json()["care_status"] is None and updated.json()["archived_at"] is not None
    assert client.patch(path, headers=clinic_headers, json={"sex": "male"}).status_code == 200

    invalid_weights = [{"weight": 4.251}, {"date": "2999-01-01"}]
    for changes in invalid_weights:
        bad_weight = client.post(path + "/weight", headers=clinic_headers, json=weight | changes)
        assert bad_weight.status_code == 422
        assert bad_weight.json()["detail"][0]["loc"] == ["body", *changes]
    recorded = client.post(path + "/weight", headers=clinic_headers, json=weight)
    assert recorded.status_code == 201
    assert recorded.json()["source"] == "clinic" and recorded.json()["weight"] == 4.25
    added = client.post(path + "/conditions", headers=clinic_headers, json=condition)
    assert added.status_code == 201
    assert added.json()["source"] == "clinic" and added.json()["title"] == "Аллергия"
    owner_path = f"/api/pets/{pet.id}"
    for resource, item in (("observations", recorded.json()), ("conditions", added.json())):
        assert client.get(f"{owner_path}/{resource}", headers=owner_headers).json() == [item]
        forbidden_edit = client.patch(
            f"{owner_path}/{resource}/{item['id']}", headers=owner_headers, json={}
        )
        assert forbidden_edit.status_code == 403

    inbox = client.get("/api/notifications", headers=owner_headers).json()
    assert inbox["unread_count"] == 3
    assert [item["text"].split(": ")[-1] for item in inbox["items"]] == [
        "особенности здоровья",
        "вес",
        "порода, дата рождения, пол",
    ]
    assert {item["type"] for item in inbox["items"]} == {"pet_updated_by_clinic"}
    assert {item["link"] for item in inbox["items"]} == {"/pets"}
