from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, UploadFile, status

from app.routers.deps import ClinicId, ObservationPeriod, PetServiceDep
from app.schemas.clinic_pet import ClinicPetCard, ClinicPetUpdate, PetPhoto, WeightCreate
from app.schemas.condition import ConditionCreate, ConditionOut
from app.schemas.errors import ErrorResponse, error_responses
from app.schemas.observation import ObservationOut
from app.schemas.pet import PetOut
from app.services.pet_photos import InvalidPhotoError, PhotoTooLargeError
from app.services.pets import ClinicPetEditForbiddenError, PetNotFoundError

router = APIRouter(prefix="/clinic/pets", tags=["clinic-pets"])


@contextmanager
def _pet_access_errors() -> Iterator[None]:
    try:
        yield
    except PetNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Питомец не найден") from None
    except ClinicPetEditForbiddenError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет завершённого приёма") from None


@router.get("/{pet_id}", responses=error_responses(401, 403, 404))
def get_clinic_pet(pet_id: int, clinic_id: ClinicId, service: PetServiceDep) -> ClinicPetCard:
    with _pet_access_errors():
        return service.get_clinic_card(pet_id, clinic_id)


@router.get("/{pet_id}/observations", responses=error_responses(401, 403, 404))
def list_clinic_pet_observations(
    pet_id: int, clinic_id: ClinicId, period: ObservationPeriod, service: PetServiceDep
) -> list[ObservationOut]:
    with _pet_access_errors():
        return service.list_clinic_observations(pet_id, clinic_id, *period)


@router.patch("/{pet_id}", responses=error_responses(401, 403, 404))
def update_clinic_pet(
    pet_id: int, data: ClinicPetUpdate, clinic_id: ClinicId, service: PetServiceDep
) -> PetOut:
    with _pet_access_errors():
        return service.update_for_clinic(pet_id, clinic_id, data)


@router.post(
    "/{pet_id}/weight",
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(401, 403, 404),
)
def record_clinic_pet_weight(
    pet_id: int, data: WeightCreate, clinic_id: ClinicId, service: PetServiceDep
) -> ObservationOut:
    with _pet_access_errors():
        return service.record_weight_for_clinic(pet_id, clinic_id, data)


@router.post(
    "/{pet_id}/conditions",
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(401, 403, 404),
)
def add_clinic_pet_condition(
    pet_id: int, data: ConditionCreate, clinic_id: ClinicId, service: PetServiceDep
) -> ConditionOut:
    with _pet_access_errors():
        return service.add_condition_for_clinic(pet_id, clinic_id, data)


@router.put(
    "/{pet_id}/photo",
    responses={
        **error_responses(401, 403, 404),
        413: {"model": ErrorResponse, "description": "Фото больше 5 МБ"},
        **error_responses(415),
    },
)
def upload_clinic_pet_photo(
    pet_id: int, file: UploadFile, clinic_id: ClinicId, service: PetServiceDep
) -> PetPhoto:
    with _pet_access_errors():
        try:
            return service.update_photo_for_clinic(pet_id, clinic_id, file.file)
        except PhotoTooLargeError:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Фото больше 5 МБ") from None
        except InvalidPhotoError:
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Загрузите фото в JPEG, PNG или WebP"
            ) from None
