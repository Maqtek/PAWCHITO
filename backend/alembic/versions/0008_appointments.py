"""Этап 7. Запись к врачу: причина, комментарий, отмена, частичный индекс на слот.

Номер 0008 — следующий после 0007 (дела). Итог приёма — этап 9.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

appointment_reason = postgresql.ENUM(
    "checkup",
    "vaccination",
    "illness",
    "follow_up",
    "other",
    name="appointment_reason",
    create_type=False,
)
appointment_status = postgresql.ENUM(
    "requested", "confirmed", "completed", "cancelled", name="appointment_status", create_type=False
)
cancelled_by = postgresql.ENUM("owner", "clinic", "system", name="cancelled_by", create_type=False)
ENUMS = (appointment_reason, appointment_status, cancelled_by)


def upgrade() -> None:
    for enum in ENUMS:
        enum.create(op.get_bind())

    op.create_table(
        "appointments",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("pet_id", sa.BigInteger(), nullable=False),
        sa.Column("clinic_id", sa.BigInteger(), nullable=False),
        sa.Column("vet_id", sa.BigInteger(), nullable=False),
        sa.Column("slot_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", appointment_reason, nullable=False),
        sa.Column("reason_comment", sa.Text(), nullable=True),
        sa.Column("status", appointment_status, server_default="requested", nullable=False),
        sa.Column("cancelled_by", cancelled_by, nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("clinic_comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "date_part('minute', slot_start) IN (0, 30) AND date_part('second', slot_start) = 0",
            name=op.f("ck_appointments_slot_30min"),
        ),
        sa.CheckConstraint(
            "reason_comment IS NULL OR char_length(reason_comment) BETWEEN 1 AND 500",
            name=op.f("ck_appointments_reason_comment"),
        ),
        sa.CheckConstraint(
            "(status = 'cancelled') = (cancelled_by IS NOT NULL) "
            "AND (cancelled_by IS NULL) = (cancelled_at IS NULL)",
            name=op.f("ck_appointments_cancelled"),
        ),
        sa.CheckConstraint(
            "(cancelled_by = 'clinic') = (clinic_comment IS NOT NULL) "
            "AND (clinic_comment IS NULL OR char_length(clinic_comment) BETWEEN 1 AND 500)",
            name=op.f("ck_appointments_clinic_comment"),
        ),
        sa.ForeignKeyConstraint(
            ["pet_id"], ["pets.id"], name=op.f("fk_appointments_pet_id_pets"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["clinic_id"],
            ["clinics.id"],
            name=op.f("fk_appointments_clinic_id_clinics"),
            ondelete="RESTRICT",
        ),
        # врач — из той же клиники: ссылка на уникальную пару (id, clinic_id) в vets
        sa.ForeignKeyConstraint(
            ["vet_id", "clinic_id"],
            ["vets.id", "vets.clinic_id"],
            name=op.f("fk_appointments_vet_id_vets"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_appointments")),
    )
    # один врач, одно время — одна активная запись
    op.create_index(
        "uq_appointments_vet_slot",
        "appointments",
        ["vet_id", "slot_start"],
        unique=True,
        postgresql_where=sa.text("status IN ('requested', 'confirmed')"),
    )
    op.create_index("ix_appointments_pet_id_slot_start", "appointments", ["pet_id", "slot_start"])
    op.create_index(
        "ix_appointments_clinic_id_slot_start", "appointments", ["clinic_id", "slot_start"]
    )


def downgrade() -> None:
    op.drop_table("appointments")
    # drop_table типы не удаляет — удаляем сами
    for enum in reversed(ENUMS):
        enum.drop(op.get_bind())
