"""Календарь: сравнение названий прививок без учёта регистра на любой локали базы.

В calendar_events старый срок прививки скрывается, если позже сделали прививку
с тем же названием. Сравнение было lower(a) = lower(b): на базе с локалью C
lower() не меняет кириллицу, «Заменённая» и «заменённая» считались разными,
и в календаре оставался устаревший срок.

Теперь lower() получает явную сортировку с правилами Unicode:
pg_unicode_fast (встроенная, PostgreSQL 18 — CI и docker-compose), а если её нет
(PostgreSQL 16–17, например локальная база на Windows) — ICU "und-x-icu".
Обе дают одинаковый результат для кириллицы и не зависят от локали базы.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

# По порядку предпочтения: встроенная не зависит от версии ICU
COLLATIONS = ("pg_unicode_fast", "und-x-icu")

CALENDAR_EVENTS = """
CREATE OR REPLACE VIEW calendar_events AS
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
        AND {same_name}
        AND (later.date, later.id) > (v.date, v.id)
  )
"""

OLD_SAME_NAME = "lower(later.name) = lower(v.name)"


def same_name(collation: str) -> str:
    return f'lower(later.name COLLATE "{collation}") = lower(v.name COLLATE "{collation}")'


def unicode_collation() -> str:
    available = set(
        op.get_bind()
        .execute(
            sa.text("SELECT collname FROM pg_collation WHERE collname = ANY(:names)"),
            {"names": list(COLLATIONS)},
        )
        .scalars()
    )
    for name in COLLATIONS:
        if name in available:
            return name
    raise RuntimeError(
        "Нет сортировки с правилами Unicode: нужен PostgreSQL 18 (pg_unicode_fast) "
        "или PostgreSQL, собранный с ICU (und-x-icu)."
    )


def upgrade() -> None:
    op.execute(CALENDAR_EVENTS.format(same_name=same_name(unicode_collation())))


def downgrade() -> None:
    op.execute(CALENDAR_EVENTS.format(same_name=OLD_SAME_NAME))
