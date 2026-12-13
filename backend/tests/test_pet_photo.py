from collections.abc import Callable
from datetime import datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Clinic, User, UserRole, Vet
from app.models.appointment import Appointment
from app.models.enums import AppointmentReason, AppointmentStatus, CareStatus
from app.models.pet import Pet
from app.services.pet_photos import MAX_FILE_BYTES
from tests.conftest import auth_headers
from tests.test_admin_clinics import CLINIC


def test_photo_upload_replaces_only_after_commit(
    client: TestClient,
    db: Session,
    make_user: Callable[..., User],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(settings, "media_dir", tmp_path)
    owner = make_user()
    clinic_user = make_user(UserRole.clinic)
    other_user = make_user(UserRole.clinic)
    clinic = Clinic(**CLINIC, account=clinic_user)
    other = Clinic(**{**CLINIC, "name": "Другая клиника"}, account=other_user)
    vet = Vet(clinic=clinic, full_name="Петров")
    pet = Pet(owner=owner, name="Кот", species="cat")
    db.add_all([pet, vet, other])
    db.flush()
    now = datetime(2026, 12, 8, 10, tzinfo=ZoneInfo("Europe/Moscow"))
    visit = Appointment(
        clinic_id=clinic.id,
        pet_id=pet.id,
        vet_id=vet.id,
        slot_start=now,
        reason=AppointmentReason.checkup,
        status=AppointmentStatus.confirmed,
    )
    db.add(visit)
    db.flush()

    path = f"/api/clinic/pets/{pet.id}/photo"
    owner_headers = auth_headers(owner)
    clinic_headers = auth_headers(clinic_user)
    with Image.new("RGB", (1600, 800), "red") as image, BytesIO() as raw:
        exif = Image.Exif()
        exif[274] = 6
        exif[270] = "Private information"
        image.save(raw, "JPEG", exif=exif)
        jpeg = raw.getvalue()

    def upload(data: bytes, headers: dict[str, str] | None = None):
        return client.put(
            path,
            headers=headers if headers is not None else clinic_headers,
            files={"file": ("untrusted.txt", data, "text/plain")},
        )

    assert upload(jpeg, {}).status_code == 401
    assert upload(jpeg, owner_headers).status_code == 403
    assert upload(jpeg, auth_headers(other_user)).status_code == 404
    assert upload(jpeg).status_code == 403
    assert not list(tmp_path.iterdir())

    visit.status = AppointmentStatus.completed
    visit.completed_at = now
    visit.conclusion = "Осмотр завершён"
    visit.care_status = CareStatus.routine
    db.flush()

    assert client.put(path, headers=clinic_headers).status_code == 422
    assert upload(b"\xff\xd8\xffbroken").status_code == 415
    assert upload(b"x" * (MAX_FILE_BYTES + 1)).status_code == 413
    with Image.new("RGB", (10, 10)) as image, BytesIO() as raw:
        image.save(raw, "GIF")
        assert upload(raw.getvalue()).status_code == 415
    assert not list(tmp_path.iterdir())

    uploaded = upload(jpeg)
    assert uploaded.status_code == 200, uploaded.text
    first = uploaded.json()["photo_url"]
    image_response = client.get(first)
    assert image_response.status_code == 200
    assert image_response.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(image_response.content)) as image:
        assert image.format == "WEBP"
        assert image.size == (512, 1024)
        assert not image.getexif()
    owner_pet_path = f"/api/pets/{pet.id}"
    assert client.get(owner_pet_path, headers=owner_headers).json()["photo_url"] == first

    with patch(
        "app.services.pets.PetService._notify_clinic_update",
        side_effect=RuntimeError("test rollback"),
    ) as notify:
        failure = upload(jpeg)
    assert failure.status_code == 500, failure.text
    notify.assert_called_once()
    assert [file.name for file in tmp_path.iterdir()] == [first.split("/")[-1]]
    assert client.get(owner_pet_path, headers=owner_headers).json()["photo_url"] == first
    assert client.get(first).status_code == 200

    with Image.new("RGBA", (16, 8), (0, 100, 0, 0)) as image, BytesIO() as raw:
        image.save(raw, "PNG")
        replacement = upload(raw.getvalue())
    assert replacement.status_code == 200, replacement.text
    second = replacement.json()["photo_url"]
    assert second != first
    assert client.get(first).status_code == 404
    assert [file.name for file in tmp_path.iterdir()] == [second.split("/")[-1]]
    assert client.get(owner_pet_path, headers=owner_headers).json()["photo_url"] == second
    with Image.open(BytesIO(client.get(second).content)) as image:
        assert image.mode == "RGBA"

    inbox = client.get("/api/notifications", headers=owner_headers).json()
    assert inbox["unread_count"] == 2
    assert {item["type"] for item in inbox["items"]} == {"pet_updated_by_clinic"}
    assert {item["text"] for item in inbox["items"]} == {
        "Клиника «ВетДоктор» обновила данные питомца Кот: фото"
    }
