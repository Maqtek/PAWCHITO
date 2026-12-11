"""Запросы к представлению pet_timeline (этап 11)."""

from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from app.models.views import pet_timeline as tl

TIMELINE_LIMIT = 50


class TimelineRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def page(
        self, pet_id: int, before: date | None = None, limit: int = TIMELINE_LIMIT
    ) -> Sequence[Row[Any]]:
        """Страница ленты по Р-66: от новых дат к старым, строго раньше before.

        День не разрывается: если лимит пришёлся на середину дня, приходит весь день,
        поэтому следующая страница с before = дата последнего элемента ничего не теряет.
        """
        where = [tl.c.pet_id == pet_id]
        if before is not None:
            where.append(tl.c.date < before)
        # дата limit-го элемента: всё, что не раньше неё, входит в страницу целиком
        cutoff = self.session.scalar(
            select(tl.c.date)
            .where(*where)
            .order_by(tl.c.date.desc(), tl.c.type_order, tl.c.id.desc())
            .offset(limit - 1)
            .limit(1)
        )
        if cutoff is not None:
            where.append(tl.c.date >= cutoff)
        stmt = select(tl).where(*where).order_by(tl.c.date.desc(), tl.c.type_order, tl.c.id.desc())
        return self.session.execute(stmt).all()
