from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

_ID = BigInteger().with_variant(Integer, "sqlite")


class Url(Base):
    __tablename__ = "tb_urls"

    id: Mapped[int] = mapped_column(_ID, primary_key=True, autoincrement=True)
    original_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    short_code: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    stats_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Código anônimo de quem criou o link (muda todo dia), usado só para limitar abusos.
    creator_hash: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)

    @property
    def minutes(self) -> int:
        return int((self.expires_at - self.created_at).total_seconds() // 60)

    def is_expired(self, now: datetime) -> bool:
        return now > self.expires_at


class Click(Base):
    __tablename__ = "tb_clicks"

    id: Mapped[int] = mapped_column(_ID, primary_key=True, autoincrement=True)
    url_id: Mapped[int] = mapped_column(
        ForeignKey("tb_urls.id", ondelete="CASCADE"), index=True, nullable=False
    )
    clicked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    referrer: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    visitor_hash: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Por onde o clique chegou quando o link informa (ex.: "qr" para o QR Code).
    via: Mapped[str | None] = mapped_column(String(16), nullable=True)
