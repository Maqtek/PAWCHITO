"""Клиники для администратора: список, создание, изменение, скрытие и возврат.

HTTP не знает: ошибки — свои исключения, роутер превращает их в коды ответа.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import generate_temporary_password, hash_password
from app.models import Clinic, User, UserRole, Vet
from app.repositories.appointment import AppointmentRepository
from app.repositories.clinic import ClinicRepository
from app.repositories.refresh_token import RefreshTokenRepository
from app.repositories.user import UserRepository
from app.repositories.vet import VetRepository
from app.services.auth import AuthService
from app.services.booking_notifications import notify_owner_clinic_unavailable
from app.services.rate_limit import AttemptLimiter


class ClinicNotFoundError(Exception):
    pass


class ClinicHoursError(Exception):
    """Открытие не раньше закрытия — по итоговым значениям после PATCH."""


class ClinicAccountConflictError(Exception):
    """У клиники уже есть аккаунт или email занят — 409, без уточнения."""


class ClinicAccountNotFoundError(Exception):
    """У клиники нет аккаунта — сбрасывать пароль некому, 404."""


class ClinicService:
    def __init__(self, session: Session, limiter: AttemptLimiter) -> None:
        self.clinics = ClinicRepository(session)
        self.vets = VetRepository(session)
        self.appointments = AppointmentRepository(session)
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)
        self.limiter = limiter
        self.auth = AuthService(session, limiter)

    def list_all(self) -> Sequence[Clinic]:
        """Все клиники, включая скрытые."""
        return self.clinics.list_all()

    def get(self, clinic_id: int, *, for_update: bool = False) -> Clinic:
        clinic = (
            self.clinics.get_for_update(clinic_id) if for_update else self.clinics.get(clinic_id)
        )
        if clinic is None:
            raise ClinicNotFoundError
        return clinic

    def get_active(self, clinic_id: int) -> Clinic:
        """Скрытые клиники недоступны владельцу."""
        clinic = self.get(clinic_id)
        if clinic.is_archived:
            raise ClinicNotFoundError
        return clinic

    def list_vets_for_owner(
        self, clinic_id: int, *, include_on_vacation: bool = False
    ) -> Sequence[Vet]:
        self.get_active(clinic_id)
        return self.vets.list_for_owner(clinic_id, include_on_vacation=include_on_vacation)

    def create(self, **fields: Any) -> Clinic:
        return self.clinics.create(**fields)

    def update(self, clinic_id: int, changes: dict[str, Any]) -> Clinic:
        """Только присланные поля. Существующие записи не меняются — новые слоты
        считаются по новым часам (контракты, раздел 9).
        """
        clinic = self.get(clinic_id)
        opens_at = changes.get("opens_at", clinic.opens_at)
        closes_at = changes.get("closes_at", clinic.closes_at)
        if opens_at >= closes_at:
            raise ClinicHoursError
        return self.clinics.update(clinic, **changes) if changes else clinic

    def future_appointment_counts(self, clinic_id: int | None = None) -> dict[int, int]:
        now = datetime.now(ZoneInfo(settings.timezone))
        return self.appointments.future_active_counts(now, clinic_id)

    def archive(self, clinic_id: int) -> tuple[Clinic, int]:
        """Скрыть клинику. Возвращает клинику и число отменённых записей.

        Аккаунт клиники блокируется, его сессии завершаются (Р-36). Повторно — без изменений.
        Будущие активные записи отменяются, владельцы получают уведомления.
        """
        # Создание записи берёт FOR SHARE на ту же клинику (VetRepository.get_for_booking).
        clinic = self.get(clinic_id, for_update=True)
        if clinic.is_archived:
            return clinic, 0
        now = datetime.now(ZoneInfo(settings.timezone))
        clinic.archived_at = now
        cancelled = self.appointments.cancel_active_for_clinic(clinic.id, now)
        for row in cancelled:
            notify_owner_clinic_unavailable(self.clinics.session, row)
        if clinic.account is not None:
            clinic.account.is_active = False
            self.refresh_tokens.delete_all_for_user(clinic.account.id)
        self.clinics.session.flush()
        return clinic, len(cancelled)

    def restore(self, clinic_id: int) -> Clinic:
        """Вернуть клинику: аккаунт разблокирован, отменённые записи не возвращаются.
        Возврат нескрытой клиники — без изменений (Р-36).
        """
        clinic = self.get(clinic_id, for_update=True)
        if not clinic.is_archived:
            return clinic
        clinic.archived_at = None
        if clinic.account is not None:
            clinic.account.is_active = True
        self.clinics.session.flush()
        return clinic

    def create_account(self, clinic_id: int, email: str) -> tuple[User, str]:
        """Аккаунт клиники с временным паролем: при первом входе его нужно сменить.

        Возвращает пользователя и пароль — он показывается один раз, в базе только хеш.
        У скрытой клиники аккаунт сразу заблокирован (Р-36). full_name не заполняется:
        имя в ответах — название клиники (Р-35).
        """
        clinic = self.get(clinic_id, for_update=True)
        if clinic.user_id is not None:
            raise ClinicAccountConflictError
        temporary_password = generate_temporary_password()
        try:
            user = self.users.create(
                email=email,
                password_hash=hash_password(temporary_password),
                role=UserRole.clinic,
                must_change_password=True,
                is_active=not clinic.is_archived,
            )
        except IntegrityError:
            # email уже занят — уникальный индекс по lower(email); откат сделает get_db
            raise ClinicAccountConflictError from None
        # через связь, а не user_id: так user.clinic сразу знает клинику для display_name
        clinic.account = user
        self.clinics.session.flush()
        # Пауза могла остаться от попыток входа с этим email до создания аккаунта
        self.limiter.reset(email)
        return user, temporary_password

    def reset_account_password(self, clinic_id: int) -> str:
        """Новый временный пароль аккаунта клиники; показывается один раз .

        Как при создании аккаунта: при входе пароль нужно сменить. Сессии клиники
        завершаются, пауза после неудачных попыток снимается. Блокировку скрытой
        клиники сброс не снимает: войти она сможет после возврата.
        """
        clinic = self.get(clinic_id)
        if clinic.account is None:
            raise ClinicAccountNotFoundError
        temporary_password = generate_temporary_password()
        self.auth.reset_password(clinic.account, temporary_password, must_change=True)
        return temporary_password
