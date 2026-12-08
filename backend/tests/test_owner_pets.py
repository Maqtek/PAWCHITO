from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User, UserRole
from app.models.enums import ConditionKind
from app.models.health import PetCondition
from tests.conftest import auth_headers

URL = "/api/pets"
CAT = {"name": " Барсик ", "species": "cat"}


@pytest.fixture
def owner(make_user: Callable[..., User]) -> dict[str, str]:
    return auth_headers(make_user())


def test_create_edit_and_list(client: TestClient, owner: dict[str, str]) -> None:
    created = client.post(URL, json={**CAT, "breed": "  ", "owner_id": -1}, headers=owner)
    assert created.status_code == 201
    pet = created.json()
    assert pet["owner_id"] > 0
    assert pet["name"] == "Барсик" and pet["sex"] == "unknown"
    assert pet["breed"] is None and pet["photo_url"] is None and pet["care_status"] is None
    path = f"{URL}/{pet['id']}"
    assert client.get(path, headers=owner).json() == pet
    changes = {"sex": "male", "birth_date": "2020-02-29", "breed": "Британская"}
    updated = client.patch(path, json={**changes, "photo_url": "ignored"}, headers=owner)
    assert updated.json() == {**pet, **changes}
    assert client.patch(path, json={}, headers=owner).json() == updated.json()
    cleared = client.patch(path, json={"breed": None, "birth_date": None}, headers=owner)
    assert cleared.json() == {**pet, "sex": "male"}
    second = client.post(URL, json=CAT, headers=owner).json()
    assert client.get(URL, headers=owner).json() == [cleared.json(), second]


def test_archive_keeps_history_and_isolates_owners(
    client: TestClient, owner: dict[str, str], make_user: Callable[..., User], db: Session
) -> None:
    other = auth_headers(make_user())
    pet = client.post(URL, json=CAT, headers=owner).json()
    path = f"{URL}/{pet['id']}"
    condition = PetCondition(pet_id=pet["id"], kind=ConditionKind.allergy, title="Пыльца")
    db.add(condition)
    db.flush()
    condition_id = condition.id
    assert client.get(URL, headers=other).json() == []
    for method, suffix, kwargs in [
        ("GET", "", {}),
        ("PATCH", "", {"json": {"name": "Чужой"}}),
        ("POST", "/archive", {}),
    ]:
        foreign = client.request(method, path + suffix, headers=other, **kwargs)
        missing = client.request(method, f"{URL}/999999{suffix}", headers=other, **kwargs)
        assert foreign.status_code == missing.status_code == 404
        assert foreign.json() == missing.json()
    archive = client.post(path + "/archive", headers=owner)
    assert archive.status_code == 200
    archived = archive.json()["pet"]
    assert archived["archived_at"].endswith("+03:00")
    assert archive.json() == {"pet": archived, "cancelled_appointments": 0, "deleted_reminders": 0}
    assert client.post(path + "/archive", headers=owner).json() == archive.json()
    assert client.get(URL, headers=owner).json() == []
    assert client.get(URL, params={"archived": True}, headers=other).json() == []
    assert client.get(URL, params={"archived": True}, headers=owner).json() == [archived]
    assert client.get(path, headers=owner).json() == archived
    assert client.post(path + "/restore", headers=other).status_code == 404
    assert client.patch(path, json={"name": "Мурзик"}, headers=owner).status_code == 200
    restored = {**pet, "name": "Мурзик"}
    for _ in range(2):
        assert client.post(path + "/restore", headers=owner).json() == restored
    db.expire_all()
    assert db.get(PetCondition, condition_id).pet_id == pet["id"]
    assert client.get(URL, headers=owner).json() == [restored]


@pytest.mark.parametrize(
    "changes",
    [
        {"name": None},
        {"name": " "},
        {"name": "я" * 51},
        {"name": "Кот\n"},
        {"species": None},
        {"species": "bird"},
        {"sex": None},
        {"sex": "x"},
        {"breed": "я" * 101},
        {"breed": "\tпорода"},
        {"birth_date": 0},
        {"birth_date": "1899-12-31"},
        {"birth_date": "2999-01-01"},
        {"birth_date": "2022-5-1"},
        {"birth_date": "2022-02-29"},
        {"birth_date": "2022-01-01T00:00:00"},
    ],
)
def test_invalid_fields(client: TestClient, owner: dict[str, str], changes: dict[str, Any]) -> None:
    assert client.post(URL, json={**CAT, **changes}, headers=owner).status_code == 422
    assert client.patch(f"{URL}/999999", json=changes, headers=owner).status_code == 422


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", ""),
        ("POST", ""),
        ("GET", "/1"),
        ("PATCH", "/1"),
        ("POST", "/1/archive"),
        ("POST", "/1/restore"),
    ],
)
def test_owner_only(
    client: TestClient, make_user: Callable[..., User], method: str, path: str
) -> None:
    assert client.request(method, URL + path).status_code == 401
    for role in (UserRole.clinic, UserRole.admin):
        response = client.request(method, URL + path, headers=auth_headers(make_user(role)))
        assert response.status_code == 403
