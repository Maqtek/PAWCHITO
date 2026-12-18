"""Запросы к таблице vets."""

from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.config import settings
from app.models.clinic import Clinic
from app.models.vet import Vet
from app.repositories.base import BaseRepository


class VetRepository(BaseRepository[Vet]):
    model = Vet

    def list_for_clinic(self, clinic_id: int, include_archived: bool = False) -> Sequence[Vet]:
        """Врачи клиники в порядке добавления; архивные — только по запросу."""
        stmt = select(Vet).where(Vet.clinic_id == clinic_id)
        if not include_archived:
            stmt = stmt.where(Vet.archived_at.is_(None))
        return self.session.scalars(stmt.order_by(Vet.id)).all()

    def list_for_owner(self, clinic_id: int, *, include_on_vacation: bool = False) -> Sequence[Vet]:
        """Карточка клиники показывает и врачей в отпуске, мастер записи — только доступных."""
        stmt = select(Vet).where(Vet.clinic_id == clinic_id, Vet.archived_at.is_(None))
        if not include_on_vacation:
            stmt = stmt.where(Vet.on_vacation.is_(False))
        return self.session.scalars(stmt.order_by(Vet.full_name, Vet.id)).all()

    def get_for_clinic(self, vet_id: int, clinic_id: int) -> Vet | None:
        """Врач, только если он из этой клиники (иначе API отдаёт 404, Р-39)."""
        stmt = select(Vet).where(Vet.id == vet_id, Vet.clinic_id == clinic_id)
        return self.session.scalars(stmt).one_or_none()

    def set_archived(self, vet_id: int, clinic_id: int, *, archived: bool) -> Vet | None:
        stmt = select(Vet).where(Vet.id == vet_id, Vet.clinic_id == clinic_id).with_for_update()
        vet = self.session.scalars(stmt).one_or_none()
        if vet is None:
            return None

        if vet.is_archived != archived:
            vet.archived_at = datetime.now(ZoneInfo(settings.timezone)) if archived else None
            self.session.flush()

        return vet

    def get_for_booking(self, vet_id: int) -> Vet | None:
        """Сохраняем расписание и доступность врача до конца создания записи."""
        stmt = (
            select(Vet)
            .join(Vet.clinic)
            .where(Vet.id == vet_id)
            .with_for_update(read=True, of=(Clinic, Vet))
        )
        return self.session.scalars(stmt).one_or_none()
