import pytest

from app.validators import InvalidUrlError, UrlValidator

validator = UrlValidator({"blocked.com", "malicious.com"})


@pytest.mark.parametrize(
    "given, expected",
    [
        ("www.google.com", "http://www.google.com"),
        ("http://www.google.com", "http://www.google.com"),
        ("https://www.google.com", "https://www.google.com"),
        ("  https://example.com/path?q=1  ", "https://example.com/path?q=1"),
        ("http://subdomain.example.com", "http://subdomain.example.com"),
        ("https://www.gov.br", "https://www.gov.br"),
        ("https://loja.com.br/produto", "https://loja.com.br/produto"),
        ("https://g1.globo.com", "https://g1.globo.com"),
        ("https://python.org", "https://python.org"),
        ("https://fastapi.tiangolo.com", "https://fastapi.tiangolo.com"),
        ("HTTPS://Example.COM", "HTTPS://Example.COM"),
        ("https://example.com:8443/x", "https://example.com:8443/x"),
    ],
)
def test_valid_urls(given, expected):
    assert validator.validate(given) == expected


@pytest.mark.parametrize(
    "url",
    [
        "invalid-url",
        "htp://invalid.com",
        "ftp://example.com",
        "javascript://alert(1)",
        "http://",
        "http://-bad-.com",
        "http://example.c",
        "http://192.168.0.1",
        "http://localhost:8080",
        "http://exa mple.com",
        "http://example.com:99999",
    ],
)
def test_invalid_urls(url):
    with pytest.raises(InvalidUrlError):
        validator.validate(url)


@pytest.mark.parametrize("url", ["blocked.com", "https://www.blocked.com", "http://a.b.malicious.com/x"])
def test_blacklisted_domains_and_subdomains(url):
    with pytest.raises(InvalidUrlError, match="Blocked domain"):
        validator.validate(url)


def test_domain_that_only_ends_like_blacklisted_is_allowed():
    assert validator.validate("https://notblocked.com") == "https://notblocked.com"
