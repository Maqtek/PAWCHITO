from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.models import User, UserRole
from app.models.enums import NotificationType
from app.models.notification import Notification
from tests.conftest import auth_headers

URL = "/api/notifications"


def test_list_and_read_own_notifications(
    client: TestClient, db: Session, make_user: Callable[..., User]
) -> None:
    owner = make_user()
    clinic = make_user(UserRole.clinic)
    admin = make_user(UserRole.admin)
    owner_headers, clinic_headers = auth_headers(owner), auth_headers(clinic)
    added_at = datetime(2026, 12, 9, 6, tzinfo=UTC)

    def add_notifications(user_id: int, count: int, created_at: datetime) -> list[int]:
        return list(
            db.scalars(
                insert(Notification).returning(Notification.id),
                [
                    {
                        "user_id": user_id,
                        "type": NotificationType.appointment_confirmed,
                        "text": "Запись подтверждена",
                        "link": "/appointments/1",
                        "created_at": created_at,
                    }
                    for _ in range(count)
                ],
            )
        )

    newest = add_notifications(owner.id, 1, added_at + timedelta(minutes=1))[0]
    older = add_notifications(owner.id, 50, added_at)
    foreign = add_notifications(clinic.id, 1, added_at)[0]
    assert client.get(URL, params={"limit": 0}).status_code == 401
    assert client.get(URL, headers=auth_headers(admin)).status_code == 403
    for limit in (0, 51, "abc"):
        invalid = client.get(URL, headers=owner_headers, params={"limit": limit})
        assert invalid.status_code == 422
        assert invalid.json()["detail"][0]["loc"] == ["query", "limit"]

    response = client.get(URL, headers=owner_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["unread_count"] == 51
    assert [item["id"] for item in data["items"]] == [newest, *sorted(older, reverse=True)[:49]]
    assert set(data["items"][0]) == {"id", "type", "text", "link", "created_at", "read_at"}

    def newest_owner_notification() -> dict:
        return client.get(URL, headers=owner_headers, params={"limit": 1}).json()

    clinic_list = client.get(URL, headers=clinic_headers).json()
    assert clinic_list["unread_count"] == 1
    assert [item["id"] for item in clinic_list["items"]] == [foreign]
    assert client.post(f"{URL}/{foreign}/read", headers=owner_headers).status_code == 404

    read = client.post(f"{URL}/{newest}/read", headers=owner_headers)
    assert read.status_code == 204 and read.content == b""
    data = newest_owner_notification()
    assert data["unread_count"] == 50 and len(data["items"]) == 1
    first_read = data["items"][0]["read_at"]
    assert first_read is not None
    assert client.post(f"{URL}/{newest}/read", headers=owner_headers).status_code == 204
    assert newest_owner_notification()["items"][0]["read_at"] == first_read

    read_all = client.post(f"{URL}/read-all", headers=owner_headers)
    assert read_all.status_code == 204 and read_all.content == b""
    assert client.post(f"{URL}/read-all", headers=owner_headers).status_code == 204
    assert client.get(f"{URL}/unread-count", headers=owner_headers).json() == {"unread_count": 0}
    assert newest_owner_notification()["items"][0]["read_at"] == first_read
    assert client.get(f"{URL}/unread-count", headers=clinic_headers).json() == {"unread_count": 1}
