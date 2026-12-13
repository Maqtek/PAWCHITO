from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.prescription import Prescription
from app.repositories.health import VaccinationRepository
from app.schemas.appointment import AppointmentOut, AppointmentOutcomeOut, PrescriptionOut
from app.schemas.vaccination import VaccinationOut


def appointment_outputs(db: Session, rows: Sequence[Appointment]) -> list[AppointmentOut]:
    completed = [row.id for row in rows if row.completed_at is not None]
    by_appointment: dict[int, list[VaccinationOut]] = defaultdict(list)
    if completed:
        for vaccination in VaccinationRepository(db).list_for_appointments(completed):
            if vaccination.appointment_id is not None:
                by_appointment[vaccination.appointment_id].append(
                    VaccinationOut.model_validate(vaccination)
                )
    return [_appointment_out(row, by_appointment[row.id]) for row in rows]


def _appointment_out(row: Appointment, vaccinations: list[VaccinationOut]) -> AppointmentOut:
    result = AppointmentOut.model_validate(row, from_attributes=True)
    if row.completed_at is not None:
        result.outcome = AppointmentOutcomeOut.model_validate(
            {
                "conclusion": row.conclusion,
                "recommendations": row.recommendations,
                "care_status": row.care_status,
                "completed_at": row.completed_at,
                "prescriptions": [
                    prescription_out(prescription) for prescription in row.prescriptions
                ],
                "vaccinations": vaccinations,
            }
        )
    return result


def prescription_out(row: Prescription) -> PrescriptionOut:
    return PrescriptionOut(
        id=row.id,
        drug=row.drug,
        dosage=row.dosage,
        times=[time.strftime("%H:%M") for time in row.times],
        duration_days=row.duration_days,
        start_date=row.start_date,
    )
