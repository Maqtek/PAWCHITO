"""Уведомление на сайте (этап 8; БП §9, Р-55).

Создаёт только сервер при событиях записи, итога приёма и т. д.
Получатель — тот, кого касается действие, а не его автор.
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin
from app.models.enums import NotificationType, notification_type


class Notification(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("char_length(text) BETWEEN 1 AND 1000", name="text_length"),
        # путь во фронте: /appointments/20 или /clinic/appointments?date_from=…
        CheckConstraint("link LIKE '/%' AND char_length(link) <= 300", name="link"),
        # список «от новых к старым», последние 50
        Index(
            "ix_notifications_user_id_created_at",
            "user_id",
            text("created_at DESC"),
            text("id DESC"),
        ),
        # счётчик непрочитанных — фронт спрашивает раз в 60 секунд
        Index(
            "ix_notifications_user_id_unread",
            "user_id",
            postgresql_where=text("read_at IS NULL"),
        ),
    )

    # получатель: владелец или аккаунт клиники; удалён пользователь — удалены и его уведомления
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[NotificationType] = mapped_column(notification_type)
    text: Mapped[str]  # готовый текст, клички не склоняются (Р-55)
    link: Mapped[str]
    read_at: Mapped[datetime | None]  # None — не прочитано

    @property
    def is_read(self) -> bool:
        return self.read_at is not None
