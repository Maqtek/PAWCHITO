from collections.abc import Callable
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User, UserRole
from app.models.enums import DataSource
from app.models.health import Vaccination
from tests.conftest import auth_headers

BODY = {"name": " Рабис ", "date": "2024-02-29", "next_date": "2025-02-28"}


def pet_url(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post("/api/pets", headers=headers, json={"name": "Кот", "species": "cat"})
    assert response.status_code == 201
    return f"/api/pets/{response.json()['id']}"


@pytest.fixture
def owner(make_user: Callable[..., User]) -> dict[str, str]:
    return auth_headers(make_user())


def test_vaccination_lifecycle(client: TestClient, owner: dict[str, str]) -> None:
    pet = pet_url(client, owner)
    url = f"{pet}/vaccinations"
    response = client.post(
        url, headers=owner, json={**BODY, "source": "clinic", "appointment_id": 1}
    )
    assert response.status_code == 201, response.text
    first = response.json()
    assert first["source"] == "owner" and first["appointment_id"] is None
    assert first["name"] == "Рабис" and first["next_date"] == BODY["next_date"]
    second = client.post(url, headers=owner, json=BODY).json()
    older = client.post(url, headers=owner, json={"name": "А", "date": "1900-01-01"}).json()
    assert client.get(url, headers=owner).json() == [second, first, older]
    path = f"{url}/{first['id']}"
    for changes in ({"next_date": first["date"]}, {"date": first["next_date"]}):
        invalid = client.patch(path, headers=owner, json=changes)
        assert invalid.status_code == 422
        assert invalid.json()["detail"][0]["loc"] == ["body", "next_date"]
    assert client.patch(path, headers=owner, json={}).json() == first
    assert client.post(f"{pet}/archive", headers=owner).status_code == 200
    updated = client.patch(path, headers=owner, json={"name": " Новая ", "next_date": None})
    assert updated.json() == {**first, "name": "Новая", "next_date": None}
    deleted = client.delete(path, headers=owner)
    assert deleted.status_code == 204 and deleted.content == b""
    assert client.delete(path, headers=owner).status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"name": None},
        {"name": " "},
        {"name": "а" * 101},
        {"name": "а\t"},
        {"date": None},
        {"date": "2024-2-29"},
        {"date": "2023-02-29"},
        {"date": "1899-12-31"},
        {"date": "2999-01-01"},
        {"next_date": "2025-02-30"},
    ],
)
def test_bad_fields_before_lookup(
    client: TestClient, owner: dict[str, str], changes: dict[str, object]
) -> None:
    url = "/api/pets/999999/vaccinations"
    assert client.post(url, headers=owner, json={**BODY, **changes}).status_code == 422
    assert client.patch(f"{url}/1", headers=owner, json=changes).status_code == 422


def test_access_and_sources(
    client: TestClient, owner: dict[str, str], db: Session, make_user: Callable[..., User]
) -> None:
    pet = pet_url(client, owner)
    url = f"{pet}/vaccinations"
    row = Vaccination(
        pet_id=int(pet.rsplit("/", 1)[1]),
        date=date(2024, 1, 1),
        name="Рабис",
        source=DataSource.clinic,
    )
    db.add(row)
    db.flush()
    path = f"{url}/{row.id}"
    assert client.get(url).status_code == 401
    assert (
        client.post(url, headers=auth_headers(make_user(UserRole.clinic)), json={}).status_code
        == 403
    )
    assert client.get(url, headers=owner).json()[0]["source"] == "clinic"
    assert client.delete(path, headers=owner).status_code == 403
    assert client.patch(path, headers=owner, json={"next_date": None}).status_code == 403
    other = auth_headers(make_user())
    assert client.get(url, headers=other).status_code == 404
    assert client.post(url, headers=other, json=BODY).status_code == 404
    assert client.delete(path, headers=other).status_code == 404
    second_pet = pet_url(client, owner)
    misplaced = f"{second_pet}/vaccinations/{row.id}"
    assert client.patch(misplaced, headers=owner, json={}).status_code == 404
    assert client.delete(misplaced, headers=owner).status_code == 404
    assert client.get(url, headers=owner).json()[0]["id"] == row.id
