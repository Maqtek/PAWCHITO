"""Запросы к таблицам здоровья: pet_conditions, observations, vaccinations.

get_for_pet во всех трёх: запись ищется только у этого питомца —
запись другого питомца для API то же, что несуществующая (404, Р-47).
"""

import datetime as dt
from collections.abc import Sequence

from sqlalchemy import select

from app.models.appointment import Appointment
from app.models.health import Observation, PetCondition, Vaccination
from app.repositories.base import BaseRepository


class PetConditionRepository(BaseRepository[PetCondition]):
    model = PetCondition

    def list_active_for_pet(self, pet_id: int) -> Sequence[PetCondition]:
        """Неархивные особенности в порядке добавления (Р-44)."""
        stmt = (
            select(PetCondition)
            .where(PetCondition.pet_id == pet_id, PetCondition.archived_at.is_(None))
            .order_by(PetCondition.id)
        )
        return self.session.scalars(stmt).all()

    def get_for_pet(
        self, condition_id: int, pet_id: int, *, for_update: bool = False
    ) -> PetCondition | None:
        stmt = select(PetCondition).where(
            PetCondition.id == condition_id,
            PetCondition.pet_id == pet_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.session.scalars(stmt).one_or_none()


class ObservationRepository(BaseRepository[Observation]):
    model = Observation

    def list_for_pet(
        self, pet_id: int, date_from: dt.date | None = None, date_to: dt.date | None = None
    ) -> Sequence[Observation]:
        """От новых дат к старым, в один день — от последней добавленной; границы включительно."""
        stmt = select(Observation).where(Observation.pet_id == pet_id)
        if date_from is not None:
            stmt = stmt.where(Observation.date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Observation.date <= date_to)
        stmt = stmt.order_by(Observation.date.desc(), Observation.id.desc())
        return self.session.scalars(stmt).all()

    def get_for_pet(
        self, observation_id: int, pet_id: int, *, for_update: bool = False
    ) -> Observation | None:
        stmt = select(Observation).where(
            Observation.id == observation_id, Observation.pet_id == pet_id
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.session.scalars(stmt).one_or_none()


class VaccinationRepository(BaseRepository[Vaccination]):
    model = Vaccination

    def list_for_pet(self, pet_id: int) -> Sequence[Vaccination]:
        """От владельца и от клиник, от новых дат к старым (Р-46)."""
        stmt = (
            select(Vaccination)
            .where(Vaccination.pet_id == pet_id)
            .order_by(Vaccination.date.desc(), Vaccination.id.desc())
        )
        return self.session.scalars(stmt).all()

    def list_for_appointments(self, appointment_ids: list[int]) -> Sequence[Vaccination]:
        stmt = (
            select(Vaccination)
            .join(Appointment, Vaccination.appointment_id == Appointment.id)
            .where(Appointment.id.in_(appointment_ids), Vaccination.pet_id == Appointment.pet_id)
            .order_by(Vaccination.date.desc(), Vaccination.id.desc())
        )
        return self.session.scalars(stmt).all()

    def get_for_pet(
        self, vaccination_id: int, pet_id: int, *, for_update: bool = False
    ) -> Vaccination | None:
        stmt = select(Vaccination).where(
            Vaccination.id == vaccination_id, Vaccination.pet_id == pet_id
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.session.scalars(stmt).one_or_none()
