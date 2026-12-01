import logging
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app import safety
from app.errors import (
    RateLimitError,
    StatsNotFoundError,
    UnsafeUrlError,
    UrlExpiredError,
    UrlNotFoundError,
)
from app.models import Click, Url
from app.short_code import generate_unique
from app.stats import COLUMNS, build_stats
from app.validators import UrlValidator
from app.visitors import creator_hash, visitor_hash

log = logging.getLogger("short_url")


def now_local(timezone: str) -> datetime:
    return datetime.now(ZoneInfo(timezone)).replace(tzinfo=None)


class UrlService:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings
        self.validator = UrlValidator(settings.blacklisted_domains)

    def _now(self) -> datetime:
        return now_local(self.settings.timezone)

    def _code_exists(self, code: str) -> bool:
        return bool(self.db.scalar(select(exists().where(Url.short_code == code))))

    def list_all(self) -> list[Url]:
        log.info("Fetching all URLs")
        return list(self.db.scalars(select(Url).order_by(Url.id)))

    def _check_rate_limit(self, creator: str | None, now: datetime) -> None:
        limit = self.settings.shorten_limit_per_hour
        if not creator or limit <= 0:
            return
        recent = self.db.scalar(
            select(func.count())
            .select_from(Url)
            .where(Url.creator_hash == creator, Url.created_at >= now - timedelta(hours=1))
        )
        if recent >= limit:
            raise RateLimitError(
                f"Limite de {limit} links por hora atingido. Tente novamente mais tarde."
            )

    def shorten(self, original_url: str, minutes: int | None = None, ip: str | None = None) -> Url:
        formatted = self.validator.validate(original_url)
        now = self._now()
        creator = creator_hash(self.settings.visitor_hash_secret, ip, now.date())
        self._check_rate_limit(creator, now)
        key = self.settings.safe_browsing_api_key
        if key and safety.is_unsafe(formatted, key):
            raise UnsafeUrlError("Este link foi identificado como perigoso (golpe ou vírus) e não pode ser encurtado.")
        if minutes is None:
            minutes = self.settings.default_expiration_minutes
        code = generate_unique(
            self._code_exists,
            self.settings.short_code_length,
            self.settings.short_code_max_retries,
        )
        created_at = now
        url = Url(
            original_url=formatted,
            short_code=code,
            created_at=created_at,
            expires_at=created_at + timedelta(minutes=minutes),
            stats_token=secrets.token_urlsafe(16),
            creator_hash=creator,
        )
        self.db.add(url)
        self.db.commit()
        self.db.refresh(url)
        log.info("Shortened %s -> %s (expires in %d min)", formatted, code, minutes)
        return url

    def resolve_and_count(
        self,
        short_code: str,
        referrer: str | None = None,
        user_agent: str | None = None,
        ip: str | None = None,
        via: str | None = None,
    ) -> str:
        url = self.db.scalar(select(Url).where(Url.short_code == short_code))
        if url is None:
            raise UrlNotFoundError(f"Short code not found: {short_code}")
        now = self._now()
        if url.is_expired(now):
            raise UrlExpiredError(f"URL expired: {short_code}")

        self.db.add(
            Click(
                url_id=url.id,
                clicked_at=now,
                referrer=(referrer or None) and referrer[:2048],
                user_agent=(user_agent or None) and user_agent[:512],
                visitor_hash=visitor_hash(
                    self.settings.visitor_hash_secret, ip, user_agent, now.date()
                ),
                via=via,
            )
        )
        self.db.commit()
        log.info("Redirecting to: %s", url.original_url)
        return url.original_url

    def _authorized_url(self, short_code: str, key: str) -> Url:
        url = self.db.scalar(select(Url).where(Url.short_code == short_code))
        if url is None or not url.stats_token or not secrets.compare_digest(url.stats_token, key):
            raise StatsNotFoundError("Statistics not found for this link")
        return url

    def _clicks_frame(self, url: Url) -> pd.DataFrame:
        rows = self.db.execute(
            select(Click.clicked_at, Click.referrer, Click.user_agent, Click.visitor_hash, Click.via)
            .where(Click.url_id == url.id)
            .order_by(Click.clicked_at)
        ).all()
        return pd.DataFrame(rows, columns=COLUMNS)

    def get_by_code(self, short_code: str) -> Url:
        url = self.db.scalar(select(Url).where(Url.short_code == short_code))
        if url is None:
            raise UrlNotFoundError(f"Short code not found: {short_code}")
        return url

    def get_clicks(self, short_code: str, key: str) -> tuple[Url, pd.DataFrame, datetime]:
        url = self._authorized_url(short_code, key)
        return url, self._clicks_frame(url), self._now()

    def get_stats(self, short_code: str, key: str) -> tuple[Url, dict]:
        url = self._authorized_url(short_code, key)
        clicks = self._clicks_frame(url)
        now = self._now()
        data = build_stats(clicks, url.created_at, url.expires_at, now)
        data["expired"] = url.is_expired(now)
        return url, data

    def remove_expired(self) -> int:
        expired_ids = select(Url.id).where(Url.expires_at < self._now())
        self.db.execute(delete(Click).where(Click.url_id.in_(expired_ids)))
        result = self.db.execute(delete(Url).where(Url.expires_at < self._now()))
        self.db.commit()
        log.info("Removed %d expired URLs", result.rowcount)
        return result.rowcount


def remove_expired_urls_job(session_factory: sessionmaker, settings: Settings) -> None:
    with session_factory() as db:
        UrlService(db, settings).remove_expired()
