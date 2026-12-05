from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Clinic, User, UserRole
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC

URL = "/api/clinic/vets"


@pytest.fixture
def clinic_headers(db: Session, make_user: Callable[..., User]) -> Callable[[], dict[str, str]]:
    def create() -> dict[str, str]:
        account = make_user(UserRole.clinic)
        db.add(Clinic(**CLINIC, account=account))
        db.flush()
        return auth_headers(account)

    return create


def test_manage_own_vets(client: TestClient, clinic_headers: Callable[[], dict[str, str]]) -> None:
    own, other = clinic_headers(), clinic_headers()
    response = client.post(URL, json={"full_name": " Петров ", "specialization": " "}, headers=own)
    assert response.status_code == 201
    vet = response.json()
    assert vet["full_name"] == "Петров"
    assert vet["specialization"] is None and vet["on_vacation"] is False
    assert client.get(URL, headers=own).json() == [vet]
    assert client.get(URL, headers=other, params={"include_archived": True}).json() == []
    path = f"{URL}/{vet['id']}"
    assert client.patch(path, json={}, headers=other).status_code == 404
    assert client.patch(path, json={}, headers=own).json() == vet
    changes = {"specialization": "хирург", "on_vacation": True}
    assert client.patch(path, json=changes, headers=own).json() == {**vet, **changes}
    assert (
        client.patch(path, json={"specialization": None}, headers=own).json()["specialization"]
        is None
    )


@pytest.mark.parametrize(
    "body",
    [
        {"full_name": None},
        {"full_name": "  "},
        {"full_name": "а" * 101},
        {"specialization": "врач\n"},
        {"on_vacation": 1},
        {"on_vacation": None},
    ],
)
def test_invalid_patch_before_lookup(
    client: TestClient, clinic_headers: Callable[[], dict[str, str]], body: dict[str, Any]
) -> None:
    assert client.patch(f"{URL}/999999", json=body, headers=clinic_headers()).status_code == 422


def test_create_requires_name_and_clinic(
    client: TestClient, clinic_headers: Callable[[], dict[str, str]], make_user: Callable[..., User]
) -> None:
    assert client.post(URL, json={}).status_code == 401
    for role in (UserRole.owner, UserRole.admin):
        assert client.post(URL, json={}, headers=auth_headers(make_user(role))).status_code == 403
    assert client.post(URL, json={}, headers=clinic_headers()).status_code == 422
