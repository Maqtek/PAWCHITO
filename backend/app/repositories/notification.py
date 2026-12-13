"""Запросы к таблице notifications."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from sqlalchemy import CursorResult, func, select, update

from app.models.notification import Notification
from app.repositories.base import BaseRepository

MAX_LIMIT = 50


class NotificationRepository(BaseRepository[Notification]):
    model = Notification

    def list_for_user(self, user_id: int, limit: int = MAX_LIMIT) -> Sequence[Notification]:
        """Последние уведомления пользователя, от новых к старым (Р-55)."""
        stmt = (
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
        )
        return self.session.scalars(stmt).all()

    def unread_count(self, user_id: int) -> int:
        stmt = select(func.count()).where(
            Notification.user_id == user_id, Notification.read_at.is_(None)
        )
        return self.session.scalar(stmt) or 0

    def get_owned(
        self, notification_id: int, user_id: int, *, for_update: bool = False
    ) -> Notification | None:
        """Уведомление, только если оно этого пользователя (иначе API отдаёт 404)."""
        stmt = select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user_id
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.session.scalars(stmt).one_or_none()

    def mark_read(self, notification: Notification, at: datetime) -> None:
        """Отметить прочитанным; повторно — без изменений, время первого прочтения остаётся."""
        if notification.read_at is None:
            notification.read_at = at
            self.session.flush()

    def mark_all_read(self, user_id: int, at: datetime) -> int:
        """«Прочитать все»: возвращает, сколько было непрочитанных."""
        stmt = (
            update(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
            .values(read_at=at)
            .execution_options(synchronize_session=False)
        )
        result = cast(CursorResult[Any], self.session.execute(stmt))
        return result.rowcount
