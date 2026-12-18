"""Представления базы для этапа 11 (БП §8, Р-65, Р-66).

Сами представления создают миграции (CREATE VIEW): Alembic их не генерирует,
а Base.metadata о них не знает — поэтому здесь лёгкие описания колонок для select(),
без таблиц в metadata (create_all и alembic check их не трогают).

Представление — сохранённый запрос: данных не хранит, при каждом обращении
собирает их из других таблиц.
"""

from sqlalchemy import BigInteger, Date, DateTime, Integer, Text, column, table

from app.models.enums import event_category

# Календарь: будущие события питомца одним списком — дела, записи, сроки прививок.
# Границы «сегодня … +30 дней» задаёт запрос: представление не знает, какое сегодня число.
calendar_events = table(
    "calendar_events",
    column("pet_id", BigInteger),
    column("type", Text),  # reminder | appointment | vaccination_due
    column("id", BigInteger),  # id дела, записи или прививки
    column("at", DateTime(timezone=True)),  # у срока прививки — начало дня по Москве
    column("day", Date),  # дата по Москве — для групп «Сегодня / Завтра / Позже»
    column("title", Text),  # у записи — причина обращения (значение справочника)
    column("category", event_category),
    column("type_order", Integer),  # при равном времени: дело, запись, прививка
)

# Лента истории: что было с питомцем — приёмы с итогом, курсы, прививки, наблюдения.
pet_timeline = table(
    "pet_timeline",
    column("pet_id", BigInteger),
    column("type", Text),  # appointment | prescription | vaccination | observation
    column("id", BigInteger),
    column("date", Date),
    column("type_order", Integer),  # в один день: приём, курс, прививка, наблюдение
)
