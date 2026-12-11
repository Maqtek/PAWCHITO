"""Этап 9. Итог приёма: рецепты, поля итога у записи, статус ухода и фото питомца.

Также: прививка клиники ссылается на приём, а у дел курса появляется
внешний ключ reminders.prescription_id, отложенный в 0007.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

care_status = postgresql.ENUM(
    "routine",
    "attention",
    "treatment",
    "recovery",
    "prevention",
    name="care_status",
    create_type=False,
)


def upgrade() -> None:
    care_status.create(op.get_bind())

    # рецепты
    op.create_table(
        "prescriptions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("appointment_id", sa.BigInteger(), nullable=False),
        sa.Column("drug", sa.Text(), nullable=False),
        sa.Column("dosage", sa.Text(), nullable=False),
        sa.Column("times", postgresql.ARRAY(sa.Time()), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "char_length(drug) BETWEEN 1 AND 100", name=op.f("ck_prescriptions_drug_length")
        ),
        sa.CheckConstraint(
            "char_length(dosage) BETWEEN 1 AND 100", name=op.f("ck_prescriptions_dosage_length")
        ),
        sa.CheckConstraint(
            "cardinality(times) BETWEEN 1 AND 6", name=op.f("ck_prescriptions_times")
        ),
        sa.CheckConstraint(
            "duration_days BETWEEN 1 AND 90", name=op.f("ck_prescriptions_duration_days")
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=op.f("fk_prescriptions_appointment_id_appointments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prescriptions")),
    )
    op.create_index(op.f("ix_prescriptions_appointment_id"), "prescriptions", ["appointment_id"])

    # итог приёма в записи
    op.add_column("appointments", sa.Column("conclusion", sa.Text(), nullable=True))
    op.add_column("appointments", sa.Column("recommendations", sa.Text(), nullable=True))
    op.add_column("appointments", sa.Column("care_status", care_status, nullable=True))
    op.add_column(
        "appointments", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_appointments_outcome"),
        "appointments",
        "(status = 'completed') = (completed_at IS NOT NULL) "
        "AND (completed_at IS NULL) = (conclusion IS NULL) "
        "AND (completed_at IS NULL) = (care_status IS NULL) "
        "AND (recommendations IS NULL OR completed_at IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_appointments_conclusion"),
        "appointments",
        "conclusion IS NULL OR char_length(conclusion) BETWEEN 1 AND 2000",
    )
    op.create_check_constraint(
        op.f("ck_appointments_recommendations"),
        "appointments",
        "recommendations IS NULL OR char_length(recommendations) BETWEEN 1 AND 2000",
    )

    # фото и статус ухода питомца
    op.add_column("pets", sa.Column("photo_file", sa.Text(), nullable=True))
    op.add_column("pets", sa.Column("care_status", care_status, nullable=True))
    op.add_column(
        "pets", sa.Column("care_status_set_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("pets", sa.Column("care_status_clinic_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_pets_care_status_clinic_id_clinics"),
        "pets",
        "clinics",
        ["care_status_clinic_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_pets_photo_file"),
        "pets",
        "photo_file IS NULL OR photo_file ~ '^[0-9a-f-]{32,36}\\.webp$'",
    )
    op.create_check_constraint(
        op.f("ck_pets_care_status"),
        "pets",
        "(care_status IS NULL) = (care_status_set_at IS NULL) "
        "AND (care_status IS NULL) = (care_status_clinic_id IS NULL)",
    )

    # прививка клиники — с какого приёма
    op.add_column("vaccinations", sa.Column("appointment_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_vaccinations_appointment_id_appointments"),
        "vaccinations",
        "appointments",
        ["appointment_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(op.f("ix_vaccinations_appointment_id"), "vaccinations", ["appointment_id"])
    op.create_check_constraint(
        op.f("ck_vaccinations_appointment"),
        "vaccinations",
        "appointment_id IS NULL OR source = 'clinic'",
    )

    # отложенный из 0007 внешний ключ дел курса
    op.create_foreign_key(
        op.f("fk_reminders_prescription_id_prescriptions"),
        "reminders",
        "prescriptions",
        ["prescription_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_reminders_prescription_id_prescriptions"), "reminders", type_="foreignkey"
    )

    op.drop_constraint(op.f("ck_vaccinations_appointment"), "vaccinations", type_="check")
    op.drop_index(op.f("ix_vaccinations_appointment_id"), table_name="vaccinations")
    op.drop_constraint(
        op.f("fk_vaccinations_appointment_id_appointments"), "vaccinations", type_="foreignkey"
    )
    op.drop_column("vaccinations", "appointment_id")

    op.drop_constraint(op.f("ck_pets_care_status"), "pets", type_="check")
    op.drop_constraint(op.f("ck_pets_photo_file"), "pets", type_="check")
    op.drop_constraint(op.f("fk_pets_care_status_clinic_id_clinics"), "pets", type_="foreignkey")
    for column in ("care_status_clinic_id", "care_status_set_at", "care_status", "photo_file"):
        op.drop_column("pets", column)

    for name in ("recommendations", "conclusion", "outcome"):
        op.drop_constraint(op.f(f"ck_appointments_{name}"), "appointments", type_="check")
    for column in ("completed_at", "care_status", "recommendations", "conclusion"):
        op.drop_column("appointments", column)

    op.drop_table("prescriptions")
    care_status.drop(op.get_bind())
