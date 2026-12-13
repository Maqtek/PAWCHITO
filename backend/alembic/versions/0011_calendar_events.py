"""Этап 11. Представление calendar_events — календарь питомца (БП §8, Р-65).

Представления пишутся вручную через op.execute: Alembic их не генерирует.
Даты считаются по Москве — как и всё расписание сервиса.

Revision ID: 0011
Revises: 0011_course_titles
"""

from alembic import op

revision = "0011"
down_revision = "0011_course_titles"
branch_labels = None
depends_on = None

CALENDAR_EVENTS = """
CREATE VIEW calendar_events AS
-- запланированные дела (в том числе просроченные)
SELECT r.pet_id,
       'reminder'::text AS type,
       r.id,
       r.due_at AS at,
       (r.due_at AT TIME ZONE 'Europe/Moscow')::date AS day,
       r.title,
       r.category,
       1 AS type_order
FROM reminders r
WHERE r.status = 'pending'
UNION ALL
-- записи «Заявка» и «Подтверждена»; тип события — по причине обращения (БП §5)
SELECT a.pet_id,
       'appointment'::text,
       a.id,
       a.slot_start,
       (a.slot_start AT TIME ZONE 'Europe/Moscow')::date,
       a.reason::text,
       CASE a.reason
           WHEN 'vaccination' THEN 'prevention'
           WHEN 'illness' THEN 'treatment'
           WHEN 'follow_up' THEN 'treatment'
           ELSE 'routine'
       END::event_category,
       2
FROM appointments a
WHERE a.status IN ('requested', 'confirmed')
UNION ALL
-- сроки следующих прививок; если ту же прививку уже сделали позже — срок не нужен
SELECT v.pet_id,
       'vaccination_due'::text,
       v.id,
       v.next_date::timestamp AT TIME ZONE 'Europe/Moscow',
       v.next_date,
       v.name,
       'prevention'::event_category,
       3
FROM vaccinations v
WHERE v.next_date IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM vaccinations later
      WHERE later.pet_id = v.pet_id
        AND lower(later.name) = lower(v.name)
        AND (later.date, later.id) > (v.date, v.id)
  )
"""


def upgrade() -> None:
    op.execute(CALENDAR_EVENTS)


def downgrade() -> None:
    op.execute("DROP VIEW calendar_events")
