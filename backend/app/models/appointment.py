"""Запись к врачу (этап 7; БП §5, Р-48–Р-53) и итог приёма (этап 9; БП §6, Р-56).

Итог хранится в самой записи: заключение, рекомендации, статус ухода, время завершения.
Рецепты — отдельная таблица prescriptions, прививки клиники ссылаются на запись.
"""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin
from app.models.enums import (
    REASON_CATEGORY,
    AppointmentReason,
    AppointmentStatus,
    CancelledBy,
    CareStatus,
    EventCategory,
    appointment_reason,
    appointment_status,
    cancelled_by,
    care_status,
)

if TYPE_CHECKING:
    from app.models.clinic import Clinic
    from app.models.pet import Pet
    from app.models.prescription import Prescription
    from app.models.vet import Vet

SLOT = timedelta(minutes=30)
# Статусы, которые занимают слот врача: отменённая запись слот освобождает
ACTIVE_STATUSES = (AppointmentStatus.requested, AppointmentStatus.confirmed)


class Appointment(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "appointments"
    __table_args__ = (
        # врач обязательно из той клиники, куда запись: ссылка на пару (id, clinic_id) врача
        ForeignKeyConstraint(
            ["vet_id", "clinic_id"], ["vets.id", "vets.clinic_id"], ondelete="RESTRICT"
        ),
        # слоты по 30 минут: начало только в ЧЧ:00 или ЧЧ:30
        CheckConstraint(
            "date_part('minute', slot_start) IN (0, 30) AND date_part('second', slot_start) = 0",
            name="slot_30min",
        ),
        CheckConstraint(
            "reason_comment IS NULL OR char_length(reason_comment) BETWEEN 1 AND 500",
            name="reason_comment",
        ),
        # у отменённой записи — кто и когда отменил, у остальных — пусто
        CheckConstraint(
            "(status = 'cancelled') = (cancelled_by IS NOT NULL) "
            "AND (cancelled_by IS NULL) = (cancelled_at IS NULL)",
            name="cancelled",
        ),
        # клиника при отмене обязана объяснить причину владельцу (Р-53); у других — без комментария
        CheckConstraint(
            "(cancelled_by = 'clinic') = (clinic_comment IS NOT NULL) "
            "AND (clinic_comment IS NULL OR char_length(clinic_comment) BETWEEN 1 AND 500)",
            name="clinic_comment",
        ),
        # итог есть ровно у завершённой записи: время завершения, заключение и статус ухода
        CheckConstraint(
            "(status = 'completed') = (completed_at IS NOT NULL) "
            "AND (completed_at IS NULL) = (conclusion IS NULL) "
            "AND (completed_at IS NULL) = (care_status IS NULL) "
            "AND (recommendations IS NULL OR completed_at IS NOT NULL)",
            name="outcome",
        ),
        CheckConstraint(
            "conclusion IS NULL OR char_length(conclusion) BETWEEN 1 AND 2000", name="conclusion"
        ),
        # пустые рекомендации API сохраняет как NULL
        CheckConstraint(
            "recommendations IS NULL OR char_length(recommendations) BETWEEN 1 AND 2000",
            name="recommendations",
        ),
        # один врач, одно время — одна активная запись; отменённые и завершённые не мешают
        Index(
            "uq_appointments_vet_slot",
            "vet_id",
            "slot_start",
            unique=True,
            postgresql_where=text("status IN ('requested', 'confirmed')"),
        ),
        # «Мои записи» питомца и записи клиники — по времени приёма
        Index("ix_appointments_pet_id_slot_start", "pet_id", "slot_start"),
        Index("ix_appointments_clinic_id_slot_start", "clinic_id", "slot_start"),
    )

    # питомцев и клиники не удаляют, а архивируют — история записей сохраняется
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="RESTRICT"))
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id", ondelete="RESTRICT"))
    vet_id: Mapped[int]
    slot_start: Mapped[datetime]
    reason: Mapped[AppointmentReason] = mapped_column(appointment_reason)
    reason_comment: Mapped[str | None]
    status: Mapped[AppointmentStatus] = mapped_column(
        appointment_status, server_default=AppointmentStatus.requested.value
    )
    cancelled_by: Mapped[CancelledBy | None] = mapped_column(cancelled_by)
    cancelled_at: Mapped[datetime | None]
    clinic_comment: Mapped[str | None]  # причина отмены клиникой — для владельца
    # итог приёма (этап 9); после сохранения не редактируется
    conclusion: Mapped[str | None]
    recommendations: Mapped[str | None]
    care_status: Mapped[CareStatus | None] = mapped_column(care_status)
    completed_at: Mapped[datetime | None]

    pet: Mapped["Pet"] = relationship()
    clinic: Mapped["Clinic"] = relationship()
    # врач связан составным ключом (vet_id, clinic_id); для чтения хватает vet_id
    vet: Mapped["Vet"] = relationship(
        primaryjoin="Appointment.vet_id == Vet.id",
        foreign_keys="Appointment.vet_id",
        viewonly=True,
    )

    # passive_deletes="all": удаление записи с рецептами запрещает сама база (RESTRICT),
    # а SQLAlchemy не пытается поставить рецептам appointment_id = NULL
    prescriptions: Mapped[list["Prescription"]] = relationship(
        back_populates="appointment", order_by="Prescription.id", passive_deletes="all"
    )

    @property
    def slot_end(self) -> datetime:
        return self.slot_start + SLOT

    @property
    def category(self) -> EventCategory:
        """Тип события в календаре — по причине обращения (БП §5)."""
        return REASON_CATEGORY[self.reason]

    @property
    def is_active(self) -> bool:
        """Заявка или подтверждена — занимает слот врача."""
        return self.status in ACTIVE_STATUSES

    def has_started(self, now: datetime) -> bool:
        """Время приёма наступило: владелец уже не отменяет (Р-48)."""
        return self.slot_start <= now

    def can_add_outcome(self, now: datetime) -> bool:
        """Итог — у подтверждённой записи, время которой наступило; повторно нельзя (Р-56)."""
        return self.status == AppointmentStatus.confirmed and self.has_started(now)
