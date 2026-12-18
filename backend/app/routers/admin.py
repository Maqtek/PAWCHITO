"""Эндпоинты /api/admin/clinics: клиники для администратора (контракты, раздел 9).

Порядок проверок: доступ (401/403, зависимость AdminUser), тело (422), поиск клиники (404),
конфликт (409). Сброс пароля клиники — #53.
"""

from fastapi import APIRouter, HTTPException, status
from fastapi.exceptions import RequestValidationError

from app.models import Clinic
from app.routers.deps import AdminUser, ClinicServiceDep
from app.schemas.clinic import (
    AdminClinicOut,
    ClinicAccountCreatedOut,
    ClinicAccountIn,
    ClinicArchivedOut,
    ClinicIn,
    ClinicPasswordResetOut,
    ClinicUpdate,
)
from app.schemas.user import UserOut
from app.services.clinics import (
    ClinicAccountConflictError,
    ClinicAccountNotFoundError,
    ClinicHoursError,
    ClinicNotFoundError,
)

router = APIRouter(prefix="/admin/clinics", tags=["admin"])


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Клиника не найдена")


def _clinic_out(clinic: Clinic, counts: dict[int, int]) -> AdminClinicOut:
    result = AdminClinicOut.model_validate(clinic)
    result.future_appointments_count = counts.get(clinic.id, 0)
    return result


@router.get("")
def list_clinics(_: AdminUser, service: ClinicServiceDep) -> list[AdminClinicOut]:
    clinics = service.list_all()
    counts = service.future_appointment_counts()
    return [_clinic_out(clinic, counts) for clinic in clinics]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_clinic(data: ClinicIn, _: AdminUser, service: ClinicServiceDep) -> AdminClinicOut:
    return AdminClinicOut.model_validate(service.create(**data.model_dump()))


@router.get("/{clinic_id}")
def get_clinic(clinic_id: int, _: AdminUser, service: ClinicServiceDep) -> AdminClinicOut:
    try:
        clinic = service.get(clinic_id)
        return _clinic_out(clinic, service.future_appointment_counts(clinic_id))
    except ClinicNotFoundError:
        raise _not_found() from None


@router.patch("/{clinic_id}")
def update_clinic(
    clinic_id: int, data: ClinicUpdate, _: AdminUser, service: ClinicServiceDep
) -> AdminClinicOut:
    try:
        clinic = service.update(clinic_id, data.model_dump(exclude_unset=True))
    except ClinicNotFoundError:
        raise _not_found() from None
    except ClinicHoursError:
        # Та же форма 422, что у проверки тела: ошибка у поля «Закрытие»
        raise RequestValidationError(
            [
                {
                    "type": "closes_before_opens",
                    "loc": ("body", "closes_at"),
                    "msg": "Закрытие — позже открытия",
                }
            ]
        ) from None
    return _clinic_out(clinic, service.future_appointment_counts(clinic_id))


@router.post("/{clinic_id}/archive")
def archive_clinic(clinic_id: int, _: AdminUser, service: ClinicServiceDep) -> ClinicArchivedOut:
    try:
        clinic, cancelled = service.archive(clinic_id)
    except ClinicNotFoundError:
        raise _not_found() from None
    return ClinicArchivedOut(
        clinic=_clinic_out(clinic, service.future_appointment_counts(clinic_id)),
        cancelled_appointments=cancelled,
    )


@router.post("/{clinic_id}/restore")
def restore_clinic(clinic_id: int, _: AdminUser, service: ClinicServiceDep) -> AdminClinicOut:
    try:
        clinic = service.restore(clinic_id)
        return _clinic_out(clinic, service.future_appointment_counts(clinic_id))
    except ClinicNotFoundError:
        raise _not_found() from None


@router.post("/{clinic_id}/account", status_code=status.HTTP_201_CREATED)
def create_clinic_account(
    clinic_id: int, data: ClinicAccountIn, _: AdminUser, service: ClinicServiceDep
) -> ClinicAccountCreatedOut:
    try:
        user, temporary_password = service.create_account(clinic_id, data.email)
    except ClinicNotFoundError:
        raise _not_found() from None
    except ClinicAccountConflictError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "У клиники уже есть аккаунт или email занят"
        ) from None
    return ClinicAccountCreatedOut(
        user=UserOut.model_validate(user), temporary_password=temporary_password
    )


@router.post("/{clinic_id}/account/reset-password")
def reset_clinic_account(
    clinic_id: int, _: AdminUser, service: ClinicServiceDep
) -> ClinicPasswordResetOut:
    try:
        temporary_password = service.reset_account_password(clinic_id)
    except ClinicNotFoundError:
        raise _not_found() from None
    except ClinicAccountNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "У клиники нет аккаунта") from None
    return ClinicPasswordResetOut(temporary_password=temporary_password)
