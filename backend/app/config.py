import logging
import os
import secrets
from dataclasses import dataclass, field

from sqlalchemy.engine import make_url

DEFAULT_CORS_ORIGINS = "http://localhost:4200,https://short-url-frontend-lime.vercel.app"


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def normalize_database_url(url: str, username: str | None = None, password: str | None = None) -> str:
    url = url.strip()
    if url.startswith("jdbc:"):
        url = url[len("jdbc:"):]
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]

    if url.startswith("sqlite"):
        return url

    parsed = make_url(url)
    if username and not parsed.username:
        parsed = parsed.set(username=username, password=password or None)
    return parsed.render_as_string(hide_password=False)


@dataclass(frozen=True)
class Settings:
    database_url: str
    frontend_url: str = "http://localhost:4200"
    public_base_url: str | None = None
    cors_origins: list[str] = field(default_factory=lambda: _csv(DEFAULT_CORS_ORIGINS))
    short_code_length: int = 8
    short_code_max_retries: int = 3
    default_expiration_minutes: int = 10_080
    blacklisted_domains: list[str] = field(default_factory=lambda: ["malicious.com", "spam.net"])
    timezone: str = "America/Sao_Paulo"
    enable_scheduler: bool = True
    visitor_hash_secret: str = field(default_factory=lambda: secrets.token_hex(32))
    # Na Vercel a API não fica ligada o tempo todo: a limpeza vira um Cron Job
    # (que chama /api/cleanup com CRON_SECRET) e o IP vem do cabeçalho x-real-ip.
    on_vercel: bool = False
    cron_secret: str | None = None
    # Quantos links o mesmo IP pode criar por hora (0 = sem limite).
    shorten_limit_per_hour: int = 30
    # Chave do Google Safe Browsing. Sem ela, a verificação de links perigosos fica desligada.
    safe_browsing_api_key: str | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        raw_url = os.getenv("DATABASE_URL")
        if not raw_url:
            raise RuntimeError(
                "DATABASE_URL não definida. Copie .env.example para .env e ajuste os valores."
            )

        visitor_secret = os.getenv("VISITOR_HASH_SECRET", "").strip()
        if not visitor_secret:
            visitor_secret = secrets.token_hex(32)
            logging.getLogger("short_url").warning(
                "VISITOR_HASH_SECRET não definida: usando uma chave temporária. "
                "Visitantes únicos podem ser contados em dobro após reiniciar a API."
            )

        on_vercel = os.getenv("VERCEL") == "1"

        return cls(
            visitor_hash_secret=visitor_secret,
            on_vercel=on_vercel,
            cron_secret=os.getenv("CRON_SECRET", "").strip() or None,
            shorten_limit_per_hour=int(os.getenv("SHORTEN_LIMIT_PER_HOUR", "30")),
            safe_browsing_api_key=os.getenv("SAFE_BROWSING_API_KEY", "").strip() or None,
            database_url=normalize_database_url(
                raw_url, os.getenv("DATABASE_USERNAME"), os.getenv("DATABASE_PASSWORD")
            ),
            frontend_url=os.getenv("FRONTEND_URL", "http://localhost:4200").rstrip("/"),
            public_base_url=(os.getenv("PUBLIC_BASE_URL") or "").rstrip("/") or None,
            cors_origins=[o.rstrip("/") for o in _csv(os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS))],
            short_code_length=int(os.getenv("SHORT_CODE_LENGTH", "8")),
            short_code_max_retries=int(os.getenv("SHORT_CODE_MAX_RETRIES", "3")),
            default_expiration_minutes=int(os.getenv("DEFAULT_EXPIRATION_MINUTES", "10080")),
            blacklisted_domains=_csv(os.getenv("BLACKLISTED_DOMAINS", "malicious.com,spam.net")),
            timezone=os.getenv("TIMEZONE", "America/Sao_Paulo"),
            enable_scheduler=_bool(os.getenv("ENABLE_SCHEDULER", "false" if on_vercel else "true")),
        )
