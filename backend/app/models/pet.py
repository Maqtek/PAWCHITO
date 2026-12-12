"""Питомец (этап 5). Фото и статус ухода от клиники — этап 9 (БП §6.3, §6.4)."""

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import ArchivedMixin, Base, CreatedAtMixin, IdMixin
from app.models.enums import CareStatus, PetSex, PetSpecies, care_status, pet_sex, pet_species

if TYPE_CHECKING:
    from app.models.clinic import Clinic
    from app.models.user import User


class Pet(IdMixin, ArchivedMixin, CreatedAtMixin, Base):
    """Питомца не удаляют, а архивируют: история здоровья и приёмов сохраняется. Поля — Р-41."""

    __tablename__ = "pets"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 50", name="name_length"),
        # пустую породу API сохраняет как NULL
        CheckConstraint(
            "breed IS NULL OR char_length(breed) BETWEEN 1 AND 100", name="breed_length"
        ),
        # «не позже сегодня» проверяет API: в CHECK нельзя использовать текущую дату
        CheckConstraint("birth_date IS NULL OR birth_date >= '1900-01-01'", name="birth_date"),
        # фото — только имя файла <uuid>.webp в томе media: никаких путей вида ../
        CheckConstraint(
            "photo_file IS NULL OR photo_file ~ '^[0-9a-f-]{32,36}\\.webp$'", name="photo_file"
        ),
        # статус ухода, когда и какая клиника его выставила — либо всё, либо ничего
        CheckConstraint(
            "(care_status IS NULL) = (care_status_set_at IS NULL) "
            "AND (care_status IS NULL) = (care_status_clinic_id IS NULL)",
            name="care_status",
        ),
    )

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str]
    species: Mapped[PetSpecies] = mapped_column(pet_species)
    breed: Mapped[str | None]
    birth_date: Mapped[date | None]
    sex: Mapped[PetSex] = mapped_column(pet_sex, server_default=PetSex.unknown.value)
    # фото загружает клиника; None — фронт рисует иллюстрацию по виду
    photo_file: Mapped[str | None]
    # статус ухода из последнего итога приёма; None — «появится после приёма»
    care_status: Mapped[CareStatus | None] = mapped_column(care_status)
    care_status_set_at: Mapped[datetime | None]
    care_status_clinic_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinics.id", ondelete="RESTRICT")
    )

    owner: Mapped["User"] = relationship()
    care_status_clinic: Mapped["Clinic | None"] = relationship()

    @property
    def photo_url(self) -> str | None:
        """Адрес для API: /media/3f2c9a1e.webp."""
        return f"/media/{self.photo_file}" if self.photo_file else None

    def set_care_status(self, status: CareStatus, clinic_id: int, at: datetime) -> None:
        """Статус из итога приёма: действует до следующего итога (БП §6.3)."""
        self.care_status = status
        self.care_status_clinic_id = clinic_id
        self.care_status_set_at = at
