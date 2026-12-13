from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from app.core.config import settings
from app.services.pet_photos import PHOTO_NAME

router = APIRouter(prefix="/media", include_in_schema=False)


@router.get("/{filename}")
def get_pet_photo(filename: str) -> FileResponse:
    path = settings.media_dir / filename
    if not PHOTO_NAME.fullmatch(filename) or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото не найдено")
    return FileResponse(
        path,
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
