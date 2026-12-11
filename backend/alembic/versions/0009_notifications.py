"""Этап 8. Уведомления на сайте.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

notification_type = postgresql.ENUM(
    "appointment_requested",
    "appointment_cancelled_by_owner",
    "appointment_cancelled_pet_archived",
    "appointment_confirmed",
    "appointment_cancelled_by_clinic",
    "appointment_cancelled_clinic_unavailable",
    "outcome_added",
    "pet_updated_by_clinic",
    "appointment_rescheduled",
    name="notification_type",
    create_type=False,
)


def upgrade() -> None:
    notification_type.create(op.get_bind())

    op.create_table(
        "notifications",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("type", notification_type, nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("link", sa.Text(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "char_length(text) BETWEEN 1 AND 1000", name=op.f("ck_notifications_text_length")
        ),
        sa.CheckConstraint(
            "link LIKE '/%' AND char_length(link) <= 300", name=op.f("ck_notifications_link")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        "ix_notifications_user_id_created_at",
        "notifications",
        ["user_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )
    # частичный индекс: только непрочитанные — для счётчика
    op.create_index(
        "ix_notifications_user_id_unread",
        "notifications",
        ["user_id"],
        postgresql_where=sa.text("read_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("notifications")
    notification_type.drop(op.get_bind())
