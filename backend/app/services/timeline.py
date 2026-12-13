from datetime import date

from sqlalchemy.orm import Session

from app.repositories.pet import PetRepository
from app.repositories.timeline import TimelineRepository
from app.schemas.observation import ObservationOut
from app.schemas.timeline import (
    TimelineAppointment,
    TimelineItem,
    TimelineObservation,
    TimelinePrescription,
    TimelineVaccination,
)
from app.schemas.vaccination import VaccinationOut
from app.services.appointment_views import appointment_outputs, prescription_out
from app.services.pets import PetNotFoundError


def get_pet_timeline(
    db: Session, owner_id: int, pet_id: int, before: date | None, limit: int
) -> list[TimelineItem]:
    if PetRepository(db).get_owned(pet_id, owner_id) is None:
        raise PetNotFoundError

    rows = TimelineRepository(db).page(pet_id, before, limit)
    appointments = appointment_outputs(db, [row[2] for row in rows if row[2] is not None])
    by_id = {item.id: item for item in appointments}
    result: list[TimelineItem] = []
    for kind, day, appointment, prescription, vaccination, observation in rows:
        if appointment is not None:
            result.append(
                TimelineAppointment(type="appointment", date=day, data=by_id[appointment.id])
            )
        elif prescription is not None:
            result.append(
                TimelinePrescription(
                    type="prescription", date=day, data=prescription_out(prescription)
                )
            )
        elif vaccination is not None:
            result.append(
                TimelineVaccination(
                    type="vaccination", date=day, data=VaccinationOut.model_validate(vaccination)
                )
            )
        elif observation is not None:
            result.append(
                TimelineObservation(
                    type="observation", date=day, data=ObservationOut.model_validate(observation)
                )
            )
        else:
            raise ValueError(f"Нет данных для события истории: {kind}")
    return result
