"""Приёмка основного сценария через HTTP. В БД заранее есть только администратор."""

from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import User, UserRole
from app.routers.deps import get_booking_now
from tests.conftest import PASSWORD, auth_headers
from tests.test_admin_clinics import CLINIC


def test_mvp_flow(
    client: TestClient, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2026, 12, 9, 10, tzinfo=ZoneInfo("Europe/Moscow"))
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)

    def post(path: str, body: dict, headers: dict[str, str], status: int = 201) -> dict:
        response = client.post("/api/" + path, json=body, headers=headers)
        assert response.status_code == status, (path, response.text)
        return response.json()

    admin = auth_headers(make_user(UserRole.admin))
    clinic = post("admin/clinics", {**CLINIC, "location": {"lat": 55.75, "lng": 37.61}}, admin)
    clinic_id = clinic["id"]
    account = post(f"admin/clinics/{clinic_id}/account", {"email": "clinic@example.com"}, admin)
    temporary = account["temporary_password"]
    login = post("auth/login", {"email": "clinic@example.com", "password": temporary}, {}, 200)
    changed = post(
        "auth/change-password",
        {"current_password": temporary, "new_password": PASSWORD},
        {"Authorization": f"Bearer {login['access_token']}"},
        200,
    )
    staff = {"Authorization": f"Bearer {changed['access_token']}"}
    vet = post("clinic/vets", {"full_name": "Иванов Иван Иванович"}, staff)
    registration = post(
        "auth/register",
        {"email": "owner@example.com", "password": PASSWORD, "full_name": "Анна"},
        {},
    )
    owner = {"Authorization": f"Bearer {registration['access_token']}"}
    pet_id = post("pets", {"name": "Барсик", "species": "cat"}, owner)["id"]
    path = f"/api/clinics/{clinic_id}"
    assert client.get(path, headers=owner).json()["location"] == clinic["location"]
    [doctor] = client.get(path + "/vets", headers=owner).json()
    assert doctor["id"] == vet["id"]
    slots = client.get(
        f"{path}/vets/{doctor['id']}/slots", headers=owner, params={"date": now.date().isoformat()}
    ).json()
    start = slots[0]["slot_start"]
    visit = post(
        "appointments",
        {"pet_id": pet_id, "vet_id": doctor["id"], "slot_start": start, "reason": "checkup"},
        owner,
    )
    url = f"clinic/appointments/{visit['id']}"
    assert post(url + "/confirm", {}, staff, 200)["status"] == "confirmed"
    now = datetime.fromisoformat(start) + timedelta(minutes=5)
    body = {
        "conclusion": "Осмотр",
        "care_status": "treatment",
        "prescriptions": [
            {"drug": "Капли", "dosage": "Тест", "times": ["12:00"], "duration_days": 2}
        ],
    }
    assert post(url + "/outcome", body, staff, 200)["created_reminders"] == 2
    inbox = client.get("/api/notifications", headers=owner).json()
    assert {item["type"] for item in inbox["items"]} == {"appointment_confirmed", "outcome_added"}
    home = client.get("/api/home/summary", headers=owner, params={"pet_id": pet_id}).json()
    [task] = home["today"]
    [course] = home["active_courses"]
    assert course["done"] == 0
    post(f"reminders/{task['id']}/done", {}, owner, 200)
    progress = client.get(
        f"/api/prescriptions/{course['prescription_id']}/progress", headers=owner
    ).json()
    assert (progress["done"], progress["total"]) == (1, 2)
    timeline = client.get(f"/api/pets/{pet_id}/timeline", headers=owner).json()
    assert ("appointment", visit["id"]) in [(item["type"], item["data"]["id"]) for item in timeline]
