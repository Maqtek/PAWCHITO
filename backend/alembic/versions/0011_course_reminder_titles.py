"""Дела курса вмещают полное название препарата и дозировку.

Revision ID: 0011_course_titles
Revises: 0010
"""

from alembic import op

revision = "0011_course_titles"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_reminders_title_length"), "reminders", type_="check")
    op.create_check_constraint(
        op.f("ck_reminders_title_length"),
        "reminders",
        "char_length(title) BETWEEN 1 AND CASE WHEN source = 'prescription' THEN 202 ELSE 100 END",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_reminders_title_length"), "reminders", type_="check")
    op.execute("UPDATE reminders SET title = left(title, 100) WHERE char_length(title) > 100")
    op.create_check_constraint(
        op.f("ck_reminders_title_length"), "reminders", "char_length(title) BETWEEN 1 AND 100"
    )
