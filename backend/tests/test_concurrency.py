"""Два запроса с независимыми транзакциями. Коммиты изолированы схемой PostgreSQL."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.session import get_db
from app.main import app
from app.models import (
    Appointment,
    AppointmentReason,
    AppointmentStatus,
    Base,
    CancelledBy,
    Clinic,
    Notification,
    Pet,
    Prescription,
    Reminder,
    ReminderSource,
    ReminderStatus,
    User,
    UserRole,
    Vaccination,
    Vet,
)
from app.routers.deps import get_attempt_limiter, get_booking_now
from app.services.rate_limit import AttemptLimiter
from tests.conftest import PASSWORD, auth_headers
from tests.test_admin_clinics import CLINIC

NOW = datetime(2026, 12, 9, 10, tzinfo=ZoneInfo("Europe/Moscow"))


@pytest.fixture
def isolated_db(
    engine: Engine, limiter: AttemptLimiter, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Session]:
    schema = "race_" + uuid4().hex
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    isolated = create_engine(
        engine.url,
        connect_args={
            "options": f"-c search_path={schema} -c timezone=Europe/Moscow -c lock_timeout=5000"
        },
    )
    sessions = sessionmaker(isolated, expire_on_commit=False)
    ready = Barrier(2, timeout=10)

    def request_session() -> Iterator[Session]:
        with sessions.begin() as session:
            session.execute(text("SELECT 1"))
            ready.wait()
            yield session

    try:
        Base.metadata.create_all(isolated)
        monkeypatch.setitem(app.dependency_overrides, get_db, request_session)
        monkeypatch.setitem(app.dependency_overrides, get_attempt_limiter, lambda: limiter)
        monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: NOW)
        with sessions() as db:
            yield db
    finally:
        isolated.dispose()
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))


def race(
    first: Callable[[TestClient], int], second: Callable[[TestClient], int]
) -> tuple[int, int]:
    def run(post: Callable[[TestClient], int]) -> int:
        client = TestClient(app, base_url="https://test")
        try:
            return post(client)
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(run, first)
        b = pool.submit(run, second)
        return a.result(), b.result()


def account(role: UserRole, name: str) -> User:
    return User(email=f"{name}@example.com", role=role, password_hash="unused", full_name=name)


def test_same_email(isolated_db: Session) -> None:
    def register(client: TestClient) -> int:
        return client.post(
            "/api/auth/register",
            json={"email": "same@example.com", "password": PASSWORD, "full_name": "Анна"},
        ).status_code

    assert sorted(race(register, register)) == [201, 409]
    assert isolated_db.scalars(select(User.email)).all() == ["same@example.com"]


@pytest.fixture
def participants(isolated_db: Session) -> tuple[Pet, Vet]:
    clinic = Clinic(
        **{**CLINIC, "opens_at": time(9), "closes_at": time(20)},
        account=account(UserRole.clinic, "clinic"),
    )
    pet = Pet(owner=account(UserRole.owner, "owner"), name="Барсик", species="cat")
    vet = Vet(clinic=clinic, full_name="Врач Иванов")
    isolated_db.add_all([vet, pet])
    isolated_db.commit()
    return pet, vet


@pytest.fixture
def visit(isolated_db: Session, participants: tuple[Pet, Vet]) -> Appointment:
    pet, vet = participants
    row = Appointment(
        pet_id=pet.id,
        vet_id=vet.id,
        clinic_id=vet.clinic_id,
        slot_start=NOW.replace(hour=12),
        reason=AppointmentReason.checkup,
        status=AppointmentStatus.requested,
    )
    isolated_db.add(row)
    isolated_db.commit()
    return row


def test_same_slot(isolated_db: Session, participants: tuple[Pet, Vet]) -> None:
    other = Pet(owner=account(UserRole.owner, "other"), name="Рекс", species="dog")
    first, vet = participants
    isolated_db.add(other)
    isolated_db.commit()

    def book(pet: Pet) -> Callable[[TestClient], int]:
        headers = auth_headers(pet.owner)
        body = {
            "pet_id": pet.id,
            "vet_id": vet.id,
            "reason": "checkup",
            "slot_start": NOW.replace(hour=12).isoformat(),
        }
        return lambda client: (
            client.post("/api/appointments", headers=headers, json=body).status_code
        )

    assert sorted(race(book(first), book(other))) == [201, 409]
    assert isolated_db.scalars(select(Appointment)).one().pet_id in (first.id, other.id)
    assert isolated_db.scalars(select(Notification)).one().user_id == vet.clinic.user_id


def test_confirm_and_cancel(isolated_db: Session, visit: Appointment) -> None:
    owner = auth_headers(visit.pet.owner)
    clinic = auth_headers(visit.clinic.account)
    confirm, cancel = race(
        lambda c: (
            c.post(f"/api/clinic/appointments/{visit.id}/confirm", headers=clinic).status_code
        ),
        lambda c: c.post(f"/api/appointments/{visit.id}/cancel", headers=owner).status_code,
    )
    assert cancel == 200 and confirm in (200, 409)
    isolated_db.refresh(visit)
    assert visit.status == AppointmentStatus.cancelled
    assert visit.cancelled_by == CancelledBy.owner


def test_single_outcome(isolated_db: Session, visit: Appointment) -> None:
    visit.status = AppointmentStatus.confirmed
    visit.slot_start = NOW
    isolated_db.commit()
    headers = auth_headers(visit.clinic.account)
    body = {
        "conclusion": "Осмотр",
        "care_status": "treatment",
        "prescriptions": [
            {"drug": "Капли", "dosage": "Тест", "duration_days": 1, "times": ["12:00"]}
        ],
        "vaccinations": [{"name": "Рабис", "date": "2026-12-09"}],
    }

    def complete(client: TestClient) -> int:
        return client.post(
            f"/api/clinic/appointments/{visit.id}/outcome", headers=headers, json=body
        ).status_code

    assert sorted(race(complete, complete)) == [200, 409]
    assert (
        isolated_db.scalars(select(Reminder)).one().prescription_id
        == isolated_db.scalars(select(Prescription.id)).one()
    )
    assert isolated_db.scalars(select(Vaccination)).one().appointment_id == visit.id
    assert isolated_db.scalars(select(Notification)).one().user_id == visit.pet.owner_id


def test_mark_repeating_reminder(isolated_db: Session) -> None:
    pet = Pet(owner=account(UserRole.owner, "owner"), name="Барсик", species="cat")
    task = Reminder(
        pet=pet, source=ReminderSource.custom, title="Вес", due_at=NOW, repeat_interval_days=1
    )
    isolated_db.add(task)
    isolated_db.commit()
    headers = auth_headers(pet.owner)
    url = f"/api/reminders/{task.id}"
    done, skip = race(
        lambda c: c.post(url + "/done", headers=headers).status_code,
        lambda c: c.post(url + "/skip", headers=headers).status_code,
    )
    assert sorted((done, skip)) == [200, 409]
    isolated_db.refresh(task)
    assert task.status == (ReminderStatus.done if done == 200 else ReminderStatus.skipped)
    following = isolated_db.scalars(select(Reminder).where(Reminder.id != task.id)).one()
    assert following.series_id == task.id
