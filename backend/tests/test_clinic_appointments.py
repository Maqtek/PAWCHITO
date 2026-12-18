from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import AppointmentReason, AppointmentStatus, NotificationType
from app.models.notification import Notification
from app.routers.deps import get_booking_now
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC

URL = "/api/clinic/appointments"


@pytest.mark.parametrize("unavailability", ["vacation", "archive"])
def test_clinic_appointments(
    client: TestClient,
    db: Session,
    make_user: Callable[..., User],
    monkeypatch: pytest.MonkeyPatch,
    unavailability: str,
) -> None:
    moscow = ZoneInfo("Europe/Moscow")
    now = datetime(2026, 12, 9, 10, tzinfo=moscow)
    monkeypatch.setitem(app.dependency_overrides, get_booking_now, lambda: now)
    owner = make_user()
    clinic_user = make_user(UserRole.clinic)
    other_user = make_user(UserRole.clinic)
    clinic = Clinic(**CLINIC, account=clinic_user)
    other_clinic = Clinic(**{**CLINIC, "name": "Другая клиника"}, account=other_user)
    vet = Vet(clinic=clinic, full_name="Петров П.П.")
    other_vet = Vet(clinic=other_clinic, full_name="Иванов И.И.")
    db.add_all([vet, other_vet])
    db.flush()
    headers = auth_headers(clinic_user)
    other = auth_headers(other_user)
    owner_headers = auth_headers(owner)
    pet_id = client.post(
        "/api/pets", headers=owner_headers, json={"name": "Кот", "species": "cat"}
    ).json()["id"]

    def add_appointment(
        vet: Vet, start: datetime, status: AppointmentStatus = AppointmentStatus.requested
    ) -> int:
        row = Appointment(
            vet_id=vet.id,
            clinic_id=vet.clinic_id,
            pet_id=pet_id,
            slot_start=start,
            reason=AppointmentReason.checkup,
            status=status,
        )
        db.add(row)
        db.flush()
        return row.id

    future = add_appointment(vet, now.replace(hour=21))
    past = add_appointment(vet, now.replace(hour=0), AppointmentStatus.confirmed)
    started = add_appointment(vet, now)
    foreign = add_appointment(other_vet, now.replace(hour=12))

    def ids(**params: str | int) -> list[int]:
        response = client.get(URL, headers=headers, params=params)
        assert response.status_code == 200, response.text
        return [row["id"] for row in response.json()]

    assert ids() == [past, started, future]
    assert ids(date_from="2026-12-09", date_to="2026-12-09", vet_id=vet.id) == [
        past,
        started,
        future,
    ]
    assert ids(date_to="2026-12-08") == []
    assert ids(awaiting_outcome="true") == [past]
    assert ids(requires_decision="true") == []
    vet_url = f"/api/clinic/vets/{vet.id}"
    if unavailability == "vacation":
        changed = client.patch(vet_url, headers=headers, json={"on_vacation": True})
    else:
        changed = client.post(f"{vet_url}/archive", headers=headers)
    assert changed.status_code == 200
    assert ids(requires_decision="true", status="requested", vet_id=vet.id) == [future]
    assert ids(requires_decision="true", awaiting_outcome="true") == []
    for field, value in (
        ("vet_id", other_vet.id),
        ("date_from", "2026-12-9"),
        ("requires_decision", "1"),
    ):
        invalid = client.get(URL, headers=headers, params={field: value})
        assert invalid.status_code == 422
        assert invalid.json()["detail"][0]["loc"] == ["query", field]
    assert (
        client.get(
            URL, headers=headers, params={"date_from": "2026-12-10", "date_to": "2026-12-09"}
        ).status_code
        == 422
    )

    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=owner_headers).status_code == 403
    assert client.post(f"{URL}/{future}/confirm", headers=other).status_code == 404
    assert (
        client.post(f"{URL}/{foreign}/cancel", headers=headers, json={"comment": " "}).status_code
        == 422
    )
    assert (
        client.post(
            f"{URL}/{foreign}/cancel", headers=headers, json={"comment": "Причина"}
        ).status_code
        == 404
    )
    assert client.post(f"{URL}/{started}/confirm", headers=headers).status_code == 409

    confirm = client.post(f"{URL}/{future}/confirm", headers=headers)
    assert confirm.status_code == 200
    assert confirm.json()["status"] == "confirmed"
    assert ids(requires_decision="true", status="confirmed") == [future]
    if unavailability == "vacation":
        restored = client.patch(vet_url, headers=headers, json={"on_vacation": False})
    else:
        restored = client.post(f"{vet_url}/restore", headers=headers)
    assert restored.status_code == 200
    assert ids(requires_decision="true") == []
    assert ids(status="confirmed") == [past, future]
    assert client.post(f"{URL}/{future}/confirm", headers=headers).status_code == 409
    cancel = client.post(
        f"{URL}/{past}/cancel", headers=headers, json={"comment": " Неявка\nПозвоните "}
    )
    assert cancel.status_code == 200
    assert cancel.json()["cancelled_by"] == "clinic"
    assert cancel.json()["clinic_comment"] == "Неявка\nПозвоните"
    assert (
        client.post(f"{URL}/{past}/cancel", headers=headers, json={"comment": "Повтор"}).status_code
        == 409
    )
    notices = db.scalars(
        select(Notification).where(Notification.user_id == owner.id).order_by(Notification.id)
    ).all()
    assert [(notice.type, notice.link) for notice in notices] == [
        (NotificationType.appointment_confirmed, f"/appointments/{future}"),
        (NotificationType.appointment_cancelled_by_clinic, f"/appointments/{past}"),
    ]
    assert notices[0].text == (
        "Клиника «ВетДоктор» подтвердила запись: Кот, 9 декабря в 21:00, врач Петров П.П."
    )
    assert notices[1].text == (
        "Клиника «ВетДоктор» отменила запись: Кот, 9 декабря в 00:00. "
        "Комментарий: «Неявка\nПозвоните»"
    )
