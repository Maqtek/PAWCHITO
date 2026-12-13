"""Этап 11. Представление pet_timeline — лента истории питомца (БП §8, Р-66).

Представления пишутся вручную через op.execute: Alembic их не генерирует.

Revision ID: 0012
Revises: 0011
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

PET_TIMELINE = """
CREATE VIEW pet_timeline AS
-- завершённые приёмы с итогом — день приёма по Москве
SELECT a.pet_id,
       'appointment'::text AS type,
       a.id,
       (a.slot_start AT TIME ZONE 'Europe/Moscow')::date AS date,
       1 AS type_order
FROM appointments a
WHERE a.status = 'completed'
UNION ALL
-- курсы — рецепты из итогов, по дате начала
SELECT a.pet_id, 'prescription'::text, p.id, p.start_date, 2
FROM prescriptions p
JOIN appointments a ON a.id = p.appointment_id
WHERE a.status = 'completed'
UNION ALL
SELECT v.pet_id, 'vaccination'::text, v.id, v.date, 3
FROM vaccinations v
UNION ALL
SELECT o.pet_id, 'observation'::text, o.id, o.date, 4
FROM observations o
"""


def upgrade() -> None:
    op.execute(PET_TIMELINE)


def downgrade() -> None:
    op.execute("DROP VIEW pet_timeline")
