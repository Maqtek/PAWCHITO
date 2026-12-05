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


def test_archive_and_restore_vet(
    client: TestClient, clinic_headers: Callable[[], dict[str, str]]
) -> None:
    headers = clinic_headers()
    created = client.post(URL, json={"full_name": "Петров П.П."}, headers=headers)
    assert created.status_code == 201, created.text
    path = f"{URL}/{created.json()['id']}"

    # Врач уходит в отпуск до архивации. После восстановления отпуск сохраняется.
    updated = client.patch(path, json={"on_vacation": True}, headers=headers)
    assert updated.status_code == 200, updated.text
    active_vet = updated.json()

    archived = client.post(f"{path}/archive", headers=headers)
    assert archived.status_code == 200, archived.text
    archived_vet = archived.json()
    assert archived_vet["archived_at"].endswith("+03:00")
    assert archived_vet == {**active_vet, "archived_at": archived_vet["archived_at"]}

    assert client.get(URL, headers=headers).json() == []
    with_archived = client.get(URL, params={"include_archived": True}, headers=headers)
    assert with_archived.status_code == 200
    assert with_archived.json() == [archived_vet]

    # Повторный запрос возвращает ту же дату архивации.
    repeated_archive = client.post(f"{path}/archive", headers=headers)
    assert repeated_archive.status_code == 200
    assert repeated_archive.json() == archived_vet

    restored = client.post(f"{path}/restore", headers=headers)
    assert restored.status_code == 200, restored.text
    assert restored.json() == active_vet
    assert client.get(URL, headers=headers).json() == [active_vet]

    repeated_restore = client.post(f"{path}/restore", headers=headers)
    assert repeated_restore.status_code == 200
    assert repeated_restore.json() == active_vet


@pytest.mark.parametrize("action", ["archive", "restore"])
def test_archive_actions_only_for_own_vet(
    client: TestClient, clinic_headers: Callable[[], dict[str, str]], action: str
) -> None:
    own, other = clinic_headers(), clinic_headers()
    created = client.post(URL, json={"full_name": "Смирнова А.В."}, headers=own)
    assert created.status_code == 201
    vet = created.json()
    path = f"{URL}/{vet['id']}"

    # Для restore проверяем чужого врача, который действительно находится в архиве.
    if action == "restore":
        archived = client.post(f"{path}/archive", headers=own)
        assert archived.status_code == 200
        vet = archived.json()

    foreign = client.post(f"{path}/{action}", headers=other)
    missing = client.post(f"{URL}/999999/{action}", headers=own)
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json() == {"detail": "Врач не найден"}

    own_vets = client.get(URL, params={"include_archived": True}, headers=own)
    assert own_vets.json() == [vet]


@pytest.mark.parametrize("action", ["archive", "restore"])
def test_archive_actions_require_clinic_role(
    client: TestClient, make_user: Callable[..., User], action: str
) -> None:
    path = f"{URL}/999999/{action}"
    assert client.post(path).status_code == 401

    for role in (UserRole.owner, UserRole.admin):
        headers = auth_headers(make_user(role))
        assert client.post(path, headers=headers).status_code == 403
