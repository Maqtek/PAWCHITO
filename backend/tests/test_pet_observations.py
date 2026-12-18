from collections.abc import Callable
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User, UserRole
from app.models.enums import DataSource
from app.models.health import Observation
from tests.conftest import auth_headers


@pytest.fixture
def diary(client: TestClient, make_user: Callable[..., User]) -> tuple[str, dict[str, str]]:
    headers = auth_headers(make_user())
    pet = client.post("/api/pets", json={"name": "Кот", "species": "cat"}, headers=headers)
    assert pet.status_code == 201
    return f"/api/pets/{pet.json()['id']}/observations", headers


def test_observation_lifecycle(client: TestClient, diary: tuple[str, dict[str, str]]) -> None:
    url, headers = diary
    rows = []
    for day in ("2024-02-28", "2024-02-29", "2024-02-29"):
        response = client.post(
            url,
            headers=headers,
            json={
                "date": day,
                "weight": 4.25,
                "note": " сон\nеда ",
                "source": "clinic",
            },
        )
        assert response.status_code == 201, response.text
        row = response.json()
        assert row["weight"] == 4.25 and row["source"] == "owner"
        assert row["note"] == "сон\nеда"
        rows.append(row)
    assert client.get(url, headers=headers).json() == rows[::-1]
    params = {"date_from": "2024-02-29", "date_to": "2024-02-29"}
    assert client.get(url, headers=headers, params=params).json() == rows[:0:-1]
    path = f"{url}/{rows[0]['id']}"
    updated = client.patch(path, headers=headers, json={"note": None}).json()
    assert updated == {**rows[0], "note": None}
    empty = client.patch(path, headers=headers, json={"weight": None})
    assert empty.status_code == 422
    assert empty.json()["detail"][0]["loc"] == ["body"]
    assert client.patch(path, headers=headers, json={}).json() == updated


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"note": " "},
        {"date": None, "note": "x"},
        {"date": "2024-2-1", "note": "x"},
        {"date": "2999-01-01", "note": "x"},
        {"date": "2023-02-29", "note": "x"},
        {"weight": True},
        {"weight": "4.2"},
        {"weight": 4.001},
        {"weight": 0.09},
        {"weight": 201},
        {"symptoms": "a" * 501},
        {"note": "а\r\nб"},
        {"appetite": "bad"},
    ],
)
def test_invalid_observation(
    client: TestClient, diary: tuple[str, dict[str, str]], changes: dict[str, object]
) -> None:
    url, headers = diary
    response = client.post(url, headers=headers, json={"date": "2024-02-29", **changes})
    assert response.status_code == 422


def test_diary_permissions(
    client: TestClient,
    diary: tuple[str, dict[str, str]],
    make_user: Callable[..., User],
    db: Session,
) -> None:
    url, owner = diary
    assert client.get(url).status_code == 401
    assert client.get(url, headers=auth_headers(make_user(UserRole.clinic))).status_code == 403
    pet_id = int(url.split("/")[3])
    record = Observation(
        pet_id=pet_id, date=date(2024, 1, 1), note="Принят", source=DataSource.clinic
    )
    db.add(record)
    db.flush()
    path = f"{url}/{record.id}"
    other = auth_headers(make_user())
    assert client.get(url, headers=other).status_code == 404
    assert client.patch(path, headers=other, json={"note": None}).status_code == 404
    assert client.post(f"/api/pets/{pet_id}/archive", headers=owner).status_code == 200
    assert client.get(url, headers=owner).json()[0]["source"] == "clinic"
    assert client.patch(path, headers=owner, json={"note": None}).status_code == 403
    for params in (
        {"date_from": "2024-2-01"},
        {"date_from": "2024-02-01", "date_to": "2024-01-01"},
    ):
        assert client.get(url, headers=owner, params=params).status_code == 422
