"""Демонстрационные данные для отдельной базы *_demo. Запуск: python -m app.seed_demo."""

import os
from datetime import datetime, time, timedelta
from decimal import Decimal
from getpass import getpass
from io import BytesIO
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.core.validation import validate_value
from app.db.session import SessionLocal
from app.models import (
    Appointment,
    AppointmentReason,
    CareStatus,
    Clinic,
    ConditionKind,
    Notification,
    Observation,
    Pet,
    PetCondition,
    PetSex,
    PetSpecies,
    Reminder,
    ReminderSource,
    ReminderStatus,
    User,
    UserRole,
    Vaccination,
    Vet,
)
from app.schemas.appointment import AppointmentCreate
from app.schemas.fields import NewPassword
from app.schemas.outcome import OutcomeCreate, PrescriptionCreate
from app.services.appointments import AppointmentService
from app.services.outcome import OutcomeService
from app.services.pet_photos import store_pet_photo
from app.services.reminders import ReminderService

TZ = ZoneInfo(settings.timezone)
ACCOUNTS = {
    "admin": (UserRole.admin, "Демо Администратор"),
    "owner1": (UserRole.owner, "Анна Демо"),
    "owner2": (UserRole.owner, "Максим Демо"),
    "clinic1": (UserRole.clinic, None),
    "clinic2": (UserRole.clinic, None),
}


def avatar(pet: Pet, fur: str, background: str) -> BytesIO:
    """Синтетический портрет для демонстрации фото без внешних файлов."""
    image = Image.new("RGB", (400, 400), background)
    draw = ImageDraw.Draw(image)
    ink = "#332635"
    for x in (100, 300):
        if pet.species == PetSpecies.cat:
            draw.polygon([(x - 38, 182), (x, 43), (x + 46, 151)], fill=fur)
        else:
            draw.ellipse((x - 69, 96, x + 55, 274), fill="#965a39")
    draw.ellipse((67, 87, 333, 335), fill=fur)
    for x in (147, 253):
        draw.ellipse((x - 10, 178, x + 10, 205), fill=ink)
        draw.ellipse((x - 5, 182, x, 187), fill="white")
    draw.ellipse((139, 211, 261, 304), fill="#fff1df")
    draw.ellipse((181, 220, 219, 244), fill=ink)
    draw.arc((167, 229, 233, 278), 35, 145, fill=ink, width=5)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def create_history(db: Session, barsik: Pet, rex: Pet, now: datetime) -> None:
    today = now.date()
    for days, weight in [(30, "4.20"), (7, "4.35"), (0, "4.40")]:
        db.add(Observation(pet=barsik, date=today - timedelta(days=days), weight=Decimal(weight)))
    db.add_all(
        [
            PetCondition(pet=barsik, kind=ConditionKind.allergy, title="Пищевая аллергия"),
            Vaccination(
                pet=barsik,
                name="Бешенство",
                date=today - timedelta(days=355),
                next_date=today + timedelta(days=10),
            ),
            Vaccination(
                pet=rex,
                name="Комплексная вакцинация",
                date=today - timedelta(days=360),
                next_date=today + timedelta(days=5),
            ),
        ]
    )
    for days, title in [
        (0, "Расчесать питомца"),
        (1, "Взвесить питомца"),
        (5, "Проверить запас корма"),
    ]:
        db.add(
            Reminder(
                pet=barsik,
                title=title,
                source=ReminderSource.custom,
                due_at=datetime.combine(today + timedelta(days=days), time(19), TZ),
            )
        )


def create_visits(
    db: Session,
    barsik: Pet,
    rex: Pet,
    luna: Pet,
    therapist: Vet,
    surgeon: Vet,
    second_vet: Vet,
    now: datetime,
) -> None:
    service = AppointmentService(db)

    def book(
        pet: Pet,
        vet: Vet,
        days: int,
        hour: int,
        reason: AppointmentReason = AppointmentReason.checkup,
    ) -> Appointment:
        slot = datetime.combine(now.date() + timedelta(days=days), time(hour), TZ)
        data = AppointmentCreate.model_validate(
            {
                "pet_id": pet.id,
                "vet_id": vet.id,
                "slot_start": slot.isoformat(),
                "reason": reason,
            }
        )
        return service.create(pet.owner_id, data, now - timedelta(days=3))

    previous = book(barsik, therapist, -2, 10, AppointmentReason.illness)
    service.confirm_for_clinic(
        previous.id, therapist.clinic_id, previous.slot_start - timedelta(hours=1)
    )
    outcome = OutcomeCreate(
        conclusion="Проведён демонстрационный осмотр",
        recommendations="Контрольный осмотр через неделю",
        care_status=CareStatus.treatment,
        prescriptions=[
            PrescriptionCreate(
                drug="Учебный препарат", dosage="Демо", times=["09:00", "18:00"], duration_days=7
            )
        ],
    )
    OutcomeService(db).complete(
        previous.id, therapist.clinic_id, outcome, previous.slot_start + timedelta(minutes=30)
    )
    doses = db.scalars(
        select(Reminder)
        .where(
            Reminder.pet_id == barsik.id,
            Reminder.source == ReminderSource.prescription,
            Reminder.due_at < datetime.combine(now.date(), time.min, TZ),
        )
        .order_by(Reminder.due_at)
    ).all()
    reminders = ReminderService(db)
    for index, dose in enumerate(doses):
        reminders.mark(
            dose.id,
            barsik.owner_id,
            ReminderStatus.skipped if index == 1 else ReminderStatus.done,
            dose.due_at,
        )

    waiting = book(rex, surgeon, -1, 15)
    service.confirm_for_clinic(
        waiting.id, surgeon.clinic_id, waiting.slot_start - timedelta(hours=1)
    )
    future = book(barsik, therapist, 2, 12, AppointmentReason.follow_up)
    service.confirm_for_clinic(future.id, therapist.clinic_id, now)
    cancelled = book(rex, surgeon, 3, 11)
    service.cancel(appointment_id=cancelled.id, owner_id=rex.owner_id, now=now)
    book(luna, second_vet, 1, 14)
    first = db.scalars(
        select(Notification)
        .where(Notification.user_id == barsik.owner_id)
        .order_by(Notification.id)
        .limit(1)
    ).one()
    first.read_at = first.created_at


def seed_demo(db: Session, password: str) -> bool:
    """Вызывается внутри одной транзакции. Повторный запуск сохраняет изменения участников демо."""
    db.execute(text("SELECT pg_advisory_xact_lock(165)"))
    emails = {key: f"demo.{key}@example.com" for key in ACCOUNTS}
    existing = db.scalars(
        select(User).where(func.lower(User.email).in_(list(emails.values())))
    ).all()
    if existing:
        if {user.email: user.role for user in existing} == {
            emails[key]: role for key, (role, _) in ACCOUNTS.items()
        }:
            return False
        raise ValueError("Часть демо-адресов занята или роли отличаются. Проверьте базу.")

    password = validate_value(NewPassword, password, "DEMO_PASSWORD")
    now = datetime.now(TZ)
    users = {
        key: User(
            email=emails[key], role=role, full_name=name, password_hash=hash_password(password)
        )
        for key, (role, name) in ACCOUNTS.items()
    }
    db.add_all(users.values())
    days = list(range(1, 8))
    paws = Clinic(
        name="Лапки",
        address="Москва, Тверская ул., 10",
        phone="+70000000001",
        opens_at=time(9),
        closes_at=time(21),
        work_days=days,
        latitude=55.7621,
        longitude=37.6091,
        account=users["clinic1"],
    )
    vet_world = Clinic(
        name="ВетМир",
        address="Москва, ул. Арбат, 20",
        phone="+70000000002",
        opens_at=time(8),
        closes_at=time(20),
        work_days=days,
        latitude=55.7501,
        longitude=37.5926,
        account=users["clinic2"],
    )
    therapist = Vet(clinic=paws, full_name="Иванов Иван Иванович", specialization="Терапевт")
    surgeon = Vet(clinic=paws, full_name="Петрова Анна Сергеевна", specialization="Хирург")
    second_vet = Vet(
        clinic=vet_world, full_name="Орлова Мария Андреевна", specialization="Терапевт"
    )
    db.add_all(
        [
            therapist,
            surgeon,
            second_vet,
            Vet(
                clinic=paws,
                full_name="Сидоров Алексей Петрович",
                specialization="Дерматолог",
                on_vacation=True,
            ),
            Vet(clinic=vet_world, full_name="Смирнов Дмитрий Олегович", specialization="Кардиолог"),
            Vet(clinic=paws, full_name="Волков Денис Олегович", archived_at=now),
            Clinic(
                name="Демо Архив",
                address="Москва, учебный стенд",
                phone="+70000000003",
                opens_at=time(9),
                closes_at=time(18),
                work_days=days,
                archived_at=now,
            ),
        ]
    )
    barsik = Pet(
        owner=users["owner1"],
        name="Барсик",
        species=PetSpecies.cat,
        sex=PetSex.male,
        breed="Британская короткошёрстная",
    )
    rex = Pet(
        owner=users["owner1"],
        name="Рекс",
        species=PetSpecies.dog,
        sex=PetSex.male,
        breed="Лабрадор",
    )
    luna = Pet(
        owner=users["owner2"],
        name="Луна",
        species=PetSpecies.cat,
        sex=PetSex.female,
        breed="Мейн-кун",
    )
    db.add_all([barsik, rex, luna])
    db.flush()
    create_history(db, barsik, rex, now)
    create_visits(db, barsik, rex, luna, therapist, surgeon, second_vet, now)
    for pet, fur, background in [
        (barsik, "#97a1b3", "#ffe4ab"),
        (rex, "#d99550", "#c5e0f9"),
        (luna, "#e5bda2", "#b8e4d8"),
    ]:
        with avatar(pet, fur, background) as photo:
            pet.photo_file = store_pet_photo(db, None, photo)
    return True


def check_database(db: Session) -> None:
    database = db.scalar(text("SELECT current_database()"))
    if not database or not database.endswith("_demo"):
        raise ValueError("Для демо нужна отдельная база с суффиксом _demo.")


def main() -> None:
    password = os.getenv("DEMO_PASSWORD") or getpass("Пароль демо-аккаунтов: ")
    try:
        with SessionLocal.begin() as db:
            check_database(db)
            created = seed_demo(db, password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print("Демо-данные созданы." if created else "Демо-аккаунты уже существуют. Изменений нет.")


if __name__ == "__main__":
    main()
