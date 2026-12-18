"""Карта клиник: точка клиники — latitude и longitude (Р-67).

Клиники, которые уже есть, остаются без точки: её ставит администратор.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clinics", sa.Column("latitude", sa.Double(), nullable=True))
    op.add_column("clinics", sa.Column("longitude", sa.Double(), nullable=True))
    # обе координаты или ни одной; широта −90…90, долгота −180…180
    op.create_check_constraint(
        op.f("ck_clinics_location"),
        "clinics",
        "(latitude IS NULL) = (longitude IS NULL) "
        "AND (latitude IS NULL OR latitude BETWEEN -90 AND 90) "
        "AND (longitude IS NULL OR longitude BETWEEN -180 AND 180)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_clinics_location"), "clinics", type_="check")
    op.drop_column("clinics", "longitude")
    op.drop_column("clinics", "latitude")
