import hashlib
import hmac
from datetime import date


def visitor_hash(secret: str, ip: str | None, user_agent: str | None, day: date) -> str | None:
    if not ip:
        return None
    day_key = hmac.new(secret.encode(), day.isoformat().encode(), hashlib.sha256).digest()
    return hmac.new(day_key, f"{ip}|{user_agent or ''}".encode(), hashlib.sha256).hexdigest()[:32]


def creator_hash(secret: str, ip: str | None, day: date) -> str | None:
    """Código anônimo de quem cria links, para limitar abusos sem guardar o IP."""
    if not ip:
        return None
    day_key = hmac.new(secret.encode(), day.isoformat().encode(), hashlib.sha256).digest()
    return hmac.new(day_key, f"creator|{ip}".encode(), hashlib.sha256).hexdigest()[:32]
