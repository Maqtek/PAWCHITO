"""Этап 10. Дела: дела курса лечения и свои дела владельца.

Номер 0007 — следующий в цепочке: этапы 7–9 (запись к врачу, уведомления,
итог приёма) ещё впереди. Внешний ключ prescription_id -> prescriptions
добавит миграция этапа 9, когда появится таблица рецептов.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

reminder_source = postgresql.ENUM(
    "prescription", "custom", name="reminder_source", create_type=False
)
reminder_status = postgresql.ENUM(
    "pending", "done", "skipped", name="reminder_status", create_type=False
)
event_category = postgresql.ENUM(
    "treatment", "routine", "prevention", name="event_category", create_type=False
)
ENUMS = (reminder_source, reminder_status, event_category)


def upgrade() -> None:
    for enum in ENUMS:
        enum.create(op.get_bind())

    op.create_table(
        "reminders",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("pet_id", sa.BigInteger(), nullable=False),
        sa.Column("source", reminder_source, nullable=False),
        sa.Column("prescription_id", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("category", event_category, server_default="routine", nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", reminder_status, server_default="pending", nullable=False),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("repeat_interval_days", sa.Integer(), nullable=True),
        sa.Column("series_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "char_length(title) BETWEEN 1 AND 100", name=op.f("ck_reminders_title_length")
        ),
        sa.CheckConstraint(
            "(source = 'prescription') = (prescription_id IS NOT NULL)",
            name=op.f("ck_reminders_source"),
        ),
        sa.CheckConstraint(
            "repeat_interval_days IS NULL "
            "OR (source = 'custom' AND repeat_interval_days BETWEEN 1 AND 365)",
            name=op.f("ck_reminders_repeat"),
        ),
        sa.CheckConstraint(
            "series_id IS NULL OR source = 'custom'", name=op.f("ck_reminders_series")
        ),
        sa.CheckConstraint(
            "(status = 'pending') = (done_at IS NULL)", name=op.f("ck_reminders_done")
        ),
        sa.ForeignKeyConstraint(
            ["pet_id"], ["pets.id"], name=op.f("fk_reminders_pet_id_pets"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminders")),
        # одна доза курса на одно время
        sa.UniqueConstraint(
            "prescription_id", "due_at", name=op.f("uq_reminders_prescription_id_due_at")
        ),
    )
    op.create_index("ix_reminders_pet_id_due_at", "reminders", ["pet_id", "due_at"])
    op.create_index(
        "ix_reminders_series_id",
        "reminders",
        ["series_id"],
        postgresql_where=sa.text("series_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("reminders")
    # drop_table типы не удаляет — удаляем сами
    for enum in reversed(ENUMS):
        enum.drop(op.get_bind())
