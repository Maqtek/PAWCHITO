"""Запросы к представлению pet_timeline (этап 11)."""

from collections.abc import Sequence
from datetime import date

from sqlalchemy import Row, and_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.appointment import Appointment
from app.models.health import Observation, Vaccination
from app.models.prescription import Prescription
from app.models.views import pet_timeline as tl

TIMELINE_LIMIT = 50
TIMELINE_MAX_LIMIT = 100


class TimelineRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def page(
        self, pet_id: int, before: date | None = None, limit: int = TIMELINE_LIMIT
    ) -> Sequence[
        Row[
            str,
            date,
            Appointment | None,
            Prescription | None,
            Vaccination | None,
            Observation | None,
        ]
    ]:
        """Страница ленты по Р-66: от новых дат к старым, строго раньше before."""
        items = select(tl).where(tl.c.pet_id == pet_id)
        if before is not None:
            items = items.where(tl.c.date < before)
        # WITH TIES включает весь последний день. Порядок внутри дня задаём после среза.
        page = items.order_by(tl.c.date.desc()).fetch(limit, with_ties=True).subquery()
        stmt = (
            select(page.c.type, page.c.date, Appointment, Prescription, Vaccination, Observation)
            .select_from(page)
            .outerjoin(Appointment, and_(page.c.type == "appointment", Appointment.id == page.c.id))
            .outerjoin(
                Prescription, and_(page.c.type == "prescription", Prescription.id == page.c.id)
            )
            .outerjoin(Vaccination, and_(page.c.type == "vaccination", Vaccination.id == page.c.id))
            .outerjoin(Observation, and_(page.c.type == "observation", Observation.id == page.c.id))
            .options(
                joinedload(Appointment.pet),
                joinedload(Appointment.clinic),
                joinedload(Appointment.vet),
                selectinload(Appointment.prescriptions),
            )
            .order_by(page.c.date.desc(), page.c.type_order, page.c.id.desc())
        )
        return self.session.execute(stmt).all()
