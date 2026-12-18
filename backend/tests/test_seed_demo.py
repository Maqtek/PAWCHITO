from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Appointment, AppointmentStatus, Pet, Reminder, ReminderStatus, User
from app.seed_demo import check_database, seed_demo

PASSWORD = "ExampleDemo42!"


@pytest.fixture(autouse=True)
def demo_media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "media_dir", tmp_path)


def test_demo_data(db: Session, client: TestClient) -> None:
    with db.begin():
        assert seed_demo(db, PASSWORD)
    with db.begin():
        assert not seed_demo(db, "AnotherPassword42!")
    assert db.scalar(select(func.count()).select_from(User)) == 5
    assert db.scalar(select(func.count()).select_from(Pet)) == 3
    assert set(db.scalars(select(Appointment.status))) == set(AppointmentStatus)
    assert set(db.scalars(select(Reminder.status))) == set(ReminderStatus)
    pet_id = db.scalar(select(Pet.id).where(Pet.name == "Барсик"))
    db.commit()

    login = client.post(
        "/api/auth/login", json={"email": "demo.owner1@example.com", "password": PASSWORD}
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    clinics = client.get("/api/clinics", headers=headers).json()
    assert len(clinics) == 2
    assert all(clinic["location"] for clinic in clinics)
    summary = client.get("/api/home/summary", params={"pet_id": pet_id}, headers=headers)
    assert summary.status_code == 200, summary.text


def test_demo_refuses_non_demo_database(db: Session) -> None:
    with pytest.raises(ValueError, match="_demo"):
        check_database(db)


def test_demo_email_conflict(db: Session, make_user: Callable[..., User]) -> None:
    make_user(email="demo.owner1@example.com")
    with pytest.raises(ValueError, match="занята"):
        seed_demo(db, PASSWORD)
    assert db.scalar(select(func.count()).select_from(User)) == 1


def test_demo_rollback(db: Session, tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="rollback"), db.begin():
        assert seed_demo(db, PASSWORD)
        db.flush()
        assert len(list(tmp_path.glob("*.webp"))) == 3
        raise RuntimeError("rollback")
    assert not list(tmp_path.iterdir())
    assert db.scalar(select(func.count()).select_from(User)) == 0
