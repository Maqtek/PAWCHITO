import logging
import re
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import settings

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_SIDE = 1024
PHOTO_NAME = re.compile(r"[0-9a-f-]{32,36}\.webp")
_logger = logging.getLogger(__name__)
_CLEANUP_KEY = "pet_photo_replacement"


class PhotoTooLargeError(Exception):
    pass


class InvalidPhotoError(Exception):
    pass


def _to_webp(file: BinaryIO) -> bytes:
    data = file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise PhotoTooLargeError
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > MAX_PIXELS:
                raise InvalidPhotoError
            oriented = ImageOps.exif_transpose(image)
            oriented.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
            mode = (
                "RGBA" if "A" in oriented.getbands() or "transparency" in oriented.info else "RGB"
            )
            with oriented.convert(mode) as result, BytesIO() as output:
                result.save(output, "WEBP", quality=85)
                return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise InvalidPhotoError from None


def _unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        _logger.warning("Не удалось удалить файл фото %s", path.name, exc_info=True)


@event.listens_for(Session, "after_commit")
def _remove_replaced_photo(db: Session) -> None:
    replacement = db.info.pop(_CLEANUP_KEY, None)
    if replacement is not None and replacement[1] is not None:
        _unlink(replacement[1])


@event.listens_for(Session, "after_rollback")
def _remove_rolled_back_photo(db: Session) -> None:
    replacement = db.info.pop(_CLEANUP_KEY, None)
    if replacement is not None:
        _unlink(replacement[0])


def store_pet_photo(db: Session, previous: str | None, file: BinaryIO) -> str:
    data = _to_webp(file)
    directory = settings.media_dir
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{uuid4().hex}.webp"
    old = directory / previous if previous is not None and PHOTO_NAME.fullmatch(previous) else None
    with path.open("xb") as target:
        db.info[_CLEANUP_KEY] = (path, old)
        target.write(data)
    return path.name
