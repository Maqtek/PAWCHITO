from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.repositories.notification import MAX_LIMIT, NotificationRepository
from app.routers.deps import DbSession, NotificationUser
from app.schemas.errors import error_responses
from app.schemas.notification import NotificationList, NotificationOut, UnreadCount

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", responses=error_responses(401, 403))
def list_notifications(
    user: NotificationUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = MAX_LIMIT,
) -> NotificationList:
    notifications = NotificationRepository(db)
    rows = notifications.list_for_user(user.id, limit)
    return NotificationList(
        unread_count=notifications.unread_count(user.id),
        items=[NotificationOut.model_validate(row) for row in rows],
    )


@router.get("/unread-count", responses=error_responses(401, 403))
def unread_count(user: NotificationUser, db: DbSession) -> UnreadCount:
    return UnreadCount(unread_count=NotificationRepository(db).unread_count(user.id))


@router.post(
    "/read-all", status_code=status.HTTP_204_NO_CONTENT, responses=error_responses(401, 403)
)
def read_all_notifications(user: NotificationUser, db: DbSession) -> None:
    NotificationRepository(db).mark_all_read(user.id, datetime.now(UTC))


@router.post(
    "/{id}/read",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 403, 404),
)
def read_notification(id: int, user: NotificationUser, db: DbSession) -> None:
    notifications = NotificationRepository(db)
    row = notifications.get_owned(id, user.id, for_update=True)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Уведомление не найдено")
    notifications.mark_read(row, datetime.now(UTC))
