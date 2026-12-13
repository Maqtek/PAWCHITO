from pydantic import BaseModel

from app.schemas.appointment import AppointmentOut
from app.schemas.condition import ConditionOut
from app.schemas.pet import PetOut
from app.schemas.vaccination import VaccinationOut


class ClinicPetCard(BaseModel):
    pet: PetOut
    conditions: list[ConditionOut]
    vaccinations: list[VaccinationOut]
    appointments: list[AppointmentOut]
