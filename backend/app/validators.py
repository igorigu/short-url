import re
from urllib.parse import urlsplit

_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*)://")
_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
_TLD = re.compile(r"^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$")


class InvalidUrlError(ValueError):
    pass


class UrlValidator:
    def __init__(self, blacklisted_domains: list[str] | set[str]):
        self.blacklisted = {d.strip().lower() for d in blacklisted_domains if d.strip()}

    def validate(self, url: str) -> str:
        url = url.strip()

        scheme_match = _SCHEME.match(url)
        if scheme_match is None:
            url = "http://" + url
        elif scheme_match.group(1).lower() not in ("http", "https"):
            raise InvalidUrlError("Invalid URL: only http and https are allowed")

        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if not host:
            raise InvalidUrlError("Invalid URL: missing domain.")

        labels = host.split(".")
        if (
            len(labels) < 2
            or not _TLD.match(labels[-1])
            or not all(_LABEL.match(label) for label in labels[:-1])
        ):
            raise InvalidUrlError(f"Invalid URL: invalid domain '{host}'")

        try:
            parts.port
        except ValueError as exc:
            raise InvalidUrlError("Invalid URL: invalid port") from exc

        if self._is_blocked(host):
            raise InvalidUrlError(f"Blocked domain: {host}")

        return url

    def _is_blocked(self, host: str) -> bool:
        return any(host == d or host.endswith("." + d) for d in self.blacklisted)
