"""Consulta ao Google Safe Browsing (API v4, Lookup) para recusar links de golpe e malware."""

import json
import logging
import urllib.request

log = logging.getLogger("short_url")

ENDPOINT = "https://safebrowsing.googleapis.com/v4/threatMatches:find"
THREAT_TYPES = ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"]


def _post(url: str, payload: dict, timeout: float) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read() or b"{}")


def is_unsafe(link: str, api_key: str, timeout: float = 3.0) -> bool:
    """True se o Google marcou o link como perigoso.

    Se a consulta falhar (rede, cota, chave inválida), o link é aceito: a verificação
    é uma camada extra e não pode derrubar o encurtador.
    """
    payload = {
        "client": {"clientId": "short-url", "clientVersion": "2.0"},
        "threatInfo": {
            "threatTypes": THREAT_TYPES,
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": link}],
        },
    }
    try:
        result = _post(f"{ENDPOINT}?key={api_key}", payload, timeout)
    except Exception as exc:  # noqa: BLE001 - qualquer falha libera o link
        log.warning("Safe Browsing indisponível (%s); link aceito sem verificação", type(exc).__name__)
        return False
    return bool(result.get("matches"))
