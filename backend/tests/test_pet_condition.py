from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User, UserRole
from app.models.enums import ConditionKind, DataSource
from app.models.health import PetCondition
from tests.conftest import auth_headers

BODY = {"kind": "allergy", "title": "Аллергия на курицу"}


@pytest.fixture
def owner(make_user: Callable[..., User]) -> dict[str, str]:
    return auth_headers(make_user())


def _pet(client: TestClient, headers: dict[str, str]) -> int:
    response = client.post("/api/pets", json={"name": "Барсик", "species": "cat"}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_create_update_and_archive(client: TestClient, owner: dict[str, str]) -> None:
    pet_id = _pet(client, owner)
    url = f"/api/pets/{pet_id}/conditions"

    created = client.post(
        url,
        json={**BODY, "title": "  Аллергия  ", "description": " Сыпь\nЗуд ", "source": "clinic"},
        headers=owner,
    )
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["pet_id"] == pet_id
    assert record["source"] == "owner"
    assert record["title"] == "Аллергия"
    assert record["description"] == "Сыпь\nЗуд"
    assert client.get(url, headers=owner).json() == [record]

    path = f"{url}/{record['id']}"
    assert client.patch(path, json={}, headers=owner).json() == record
    updated = client.patch(path, json={"kind": "chronic", "description": None}, headers=owner)
    assert updated.status_code == 200
    assert updated.json() == {**record, "kind": "chronic", "description": None}

    archived = client.post(f"{path}/archive", headers=owner)
    assert archived.status_code == 200
    assert archived.json()["archived_at"].endswith("+03:00")
    again = client.post(f"{path}/archive", headers=owner)
    assert again.status_code == 200
    assert again.json() == archived.json()
    assert client.get(url, headers=owner).json() == []


def test_owner_can_read_clinic_condition_but_cannot_change_it(
    client: TestClient, owner: dict[str, str], db: Session
) -> None:
    pet_id = _pet(client, owner)
    condition = PetCondition(
        pet_id=pet_id,
        kind=ConditionKind.chronic,
        title="Артрит",
        source=DataSource.clinic,
    )
    db.add(condition)
    db.flush()

    url = f"/api/pets/{pet_id}/conditions"
    path = f"{url}/{condition.id}"
    records = client.get(url, headers=owner).json()
    assert [(item["id"], item["source"]) for item in records] == [(condition.id, "clinic")]

    assert client.patch(path, json={"title": "Новое"}, headers=owner).status_code == 403
    assert client.post(f"{path}/archive", headers=owner).status_code == 403
    assert client.get(url, headers=owner).json() == records


def test_access_is_scoped_to_owner_and_pet(
    client: TestClient, owner: dict[str, str], make_user: Callable[..., User]
) -> None:
    other = auth_headers(make_user())
    pet_id = _pet(client, owner)
    second_pet_id = _pet(client, owner)
    url = f"/api/pets/{pet_id}/conditions"
    created = client.post(url, json=BODY, headers=owner)
    assert created.status_code == 201
    record_id = created.json()["id"]

    assert client.get(url, headers=other).status_code == 404
    assert client.post(url, json=BODY, headers=other).status_code == 404
    for headers, target in ((other, pet_id), (owner, second_pet_id)):
        path = f"/api/pets/{target}/conditions/{record_id}"
        assert client.patch(path, json={"title": "Новое"}, headers=headers).status_code == 404
        assert client.post(f"{path}/archive", headers=headers).status_code == 404

    # История остаётся доступной владельцу после архивации самого питомца.
    assert client.post(f"/api/pets/{pet_id}/archive", headers=owner).status_code == 200
    assert client.get(url, headers=owner).json() == [created.json()]


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": "other"},
        {"kind": None},
        {"title": None},
        {"title": "  "},
        {"title": "а" * 101},
        {"title": "Название\n"},
        {"description": "а" * 1001},
        {"description": "до\tпосле"},
        {"description": "до\r\nпосле"},
    ],
)
def test_invalid_fields_before_pet_lookup(
    client: TestClient, owner: dict[str, str], changes: dict[str, str | None]
) -> None:
    url = "/api/pets/999999/conditions"
    assert client.post(url, json={**BODY, **changes}, headers=owner).status_code == 422
    assert client.patch(f"{url}/1", json=changes, headers=owner).status_code == 422


def test_owner_role_required(client: TestClient, make_user: Callable[..., User]) -> None:
    url = "/api/pets/999999/conditions"
    assert client.get(url).status_code == 401
    for role in (UserRole.clinic, UserRole.admin):
        assert client.get(url, headers=auth_headers(make_user(role))).status_code == 403
