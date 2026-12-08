"""Этап 6. Здоровье: особенности, дневник, прививки.

Привязка записей клиники к приёму (appointment_id) — на этапе 9,
когда появятся записи к врачу и итог приёма.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

condition_kind = postgresql.ENUM("allergy", "chronic", name="condition_kind", create_type=False)
level = postgresql.ENUM("low", "normal", "high", name="level", create_type=False)
data_source = postgresql.ENUM("owner", "clinic", name="data_source", create_type=False)
ENUMS = (condition_kind, level, data_source)


def id_column() -> sa.Column:
    return sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False)


def created_at_column() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def source_column() -> sa.Column:
    return sa.Column("source", data_source, server_default="owner", nullable=False)


def pet_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["pet_id"], ["pets.id"], name=op.f(f"fk_{table}_pet_id_pets"), ondelete="CASCADE"
    )


def upgrade() -> None:
    for enum in ENUMS:
        enum.create(op.get_bind())

    op.create_table(
        "pet_conditions",
        id_column(),
        sa.Column("pet_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", condition_kind, nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        source_column(),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        created_at_column(),
        sa.CheckConstraint(
            "char_length(title) BETWEEN 1 AND 100", name=op.f("ck_pet_conditions_title_length")
        ),
        sa.CheckConstraint(
            "description IS NULL OR char_length(description) BETWEEN 1 AND 1000",
            name=op.f("ck_pet_conditions_description_length"),
        ),
        pet_fk("pet_conditions"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pet_conditions")),
    )
    op.create_index(op.f("ix_pet_conditions_pet_id"), "pet_conditions", ["pet_id"])

    op.create_table(
        "observations",
        id_column(),
        sa.Column("pet_id", sa.BigInteger(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("weight", sa.Numeric(5, 2), nullable=True),
        sa.Column("appetite", level, nullable=True),
        sa.Column("energy", level, nullable=True),
        sa.Column("symptoms", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        source_column(),
        created_at_column(),
        sa.CheckConstraint("date >= '1900-01-01'", name=op.f("ck_observations_date")),
        sa.CheckConstraint("weight BETWEEN 0.1 AND 200", name=op.f("ck_observations_weight")),
        sa.CheckConstraint(
            "symptoms IS NULL OR char_length(symptoms) BETWEEN 1 AND 500",
            name=op.f("ck_observations_symptoms_length"),
        ),
        sa.CheckConstraint(
            "note IS NULL OR char_length(note) BETWEEN 1 AND 1000",
            name=op.f("ck_observations_note_length"),
        ),
        sa.CheckConstraint(
            "weight IS NOT NULL OR appetite IS NOT NULL OR energy IS NOT NULL "
            "OR symptoms IS NOT NULL OR note IS NOT NULL",
            name=op.f("ck_observations_not_empty"),
        ),
        pet_fk("observations"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_observations")),
    )
    # от новых дат к старым, в один день — от последней добавленной
    op.create_index(
        "ix_observations_pet_id_date",
        "observations",
        ["pet_id", sa.text("date DESC"), sa.text("id DESC")],
    )

    op.create_table(
        "vaccinations",
        id_column(),
        sa.Column("pet_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("next_date", sa.Date(), nullable=True),
        source_column(),
        created_at_column(),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 100", name=op.f("ck_vaccinations_name_length")
        ),
        sa.CheckConstraint("date >= '1900-01-01'", name=op.f("ck_vaccinations_date")),
        sa.CheckConstraint(
            "next_date IS NULL OR next_date > date", name=op.f("ck_vaccinations_next_date")
        ),
        pet_fk("vaccinations"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vaccinations")),
    )
    op.create_index(op.f("ix_vaccinations_pet_id"), "vaccinations", ["pet_id"])


def downgrade() -> None:
    op.drop_table("vaccinations")
    op.drop_table("observations")
    op.drop_table("pet_conditions")
    # drop_table типы не удаляет — удаляем сами
    for enum in reversed(ENUMS):
        enum.drop(op.get_bind())
