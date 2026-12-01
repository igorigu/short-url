import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import normalize_database_url
from app.models import Url
from app.services import now_local
from tests.conftest import FRONTEND

DATE_RE = re.compile(r"^\d{2}-\d{2}-\d{4} \d{2}:\d{2}:\d{2}$")


def _insert(db, code, url="https://example.com", minutes=5):
    now = now_local("America/Sao_Paulo")
    db.add(Url(original_url=url, short_code=code, created_at=now, expires_at=now + timedelta(minutes=minutes)))
    db.commit()


def test_home(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.text == "Welcome to the Short URL Service!"


def test_shorten_returns_created(client):
    r = client.post("/api/shorten", json={"url": "https://example.com", "minutes": 5})
    assert r.status_code == 201
    body = r.json()
    assert re.fullmatch(r"http://testserver/api/[0-9A-Za-z]{8}", body["shortUrl"])
    assert body["minutes"] == 5
    assert DATE_RE.match(body["expiresAt"])


@pytest.mark.parametrize("payload", [{"url": "example.org"}, {"url": "example.org", "minutes": None}])
def test_shorten_without_minutes_uses_default_of_7_days(client, payload):
    r = client.post("/api/shorten", json=payload)
    assert r.status_code == 201
    assert r.json()["minutes"] == 7 * 24 * 60


def test_default_expiration_is_configurable(settings):
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(replace(settings, default_expiration_minutes=30))) as c:
        assert c.post("/api/shorten", json={"url": "example.org"}).json()["minutes"] == 30


def test_shorten_returns_stats_key_only_on_creation(client):
    body = client.post("/api/shorten", json={"url": "example.org"}).json()
    assert body["shortUrl"].endswith("/" + body["shortCode"])
    assert len(body["statsKey"]) >= 20
    listed = client.get("/api").json()
    assert "statsKey" not in listed[0]


def test_shorten_saves_normalized_url(client, db):
    r = client.post("/api/shorten", json={"url": "www.google.com", "minutes": 2})
    code = r.json()["shortUrl"].rsplit("/", 1)[1]
    saved = db.scalar(select(Url).where(Url.short_code == code))
    assert saved.original_url == "http://www.google.com"


@pytest.mark.parametrize("url", ["invalid-url", "htp://invalid.com", "http://localhost", "blocked.com"])
def test_shorten_invalid_url_returns_400(client, db, url):
    r = client.post("/api/shorten", json={"url": url, "minutes": 3})
    assert r.status_code == 400
    body = r.json()
    assert body["status"] == 400
    assert body["path"] == "/api/shorten"
    assert body["method"] == "POST"
    assert body["message"]
    assert db.scalars(select(Url)).all() == []


@pytest.mark.parametrize(
    "payload, field",
    [
        ({"url": "", "minutes": 3}, "url"),
        ({"url": "   ", "minutes": 3}, "url"),
        ({"minutes": 3}, "url"),
        ({"url": "https://example.com", "minutes": 0}, "minutes"),
        ({"url": "https://example.com", "minutes": -1}, "minutes"),
        ({"url": "https://example.com", "minutes": "abc"}, "minutes"),
    ],
)
def test_shorten_field_validation_returns_400(client, payload, field):
    r = client.post("/api/shorten", json=payload)
    assert r.status_code == 400
    body = r.json()
    assert body["message"] == "Validation error in fields"
    assert field in body["errors"]


def test_redirects_to_original_url(client, db):
    _insert(db, "abc12345", "https://www.example.com/page")
    r = client.get("/api/abc12345")
    assert r.status_code == 302
    assert r.headers["location"] == "https://www.example.com/page"


def test_unknown_code_returns_404(client):
    r = client.get("/api/naoexiste")
    assert r.status_code == 404
    assert r.json()["message"] == "Short code not found: naoexiste"


def test_expired_code_redirects_to_frontend(client, db):
    _insert(db, "expired1", minutes=-1)
    r = client.get("/api/expired1")
    assert r.status_code == 302
    assert r.headers["location"] == f"{FRONTEND}/expired"


def test_list_all(client, db):
    _insert(db, "code0001", minutes=10)
    _insert(db, "code0002", minutes=20)
    r = client.get("/api")
    assert r.status_code == 200
    body = r.json()
    assert [u["shortUrl"] for u in body] == [
        "http://testserver/api/code0001",
        "http://testserver/api/code0002",
    ]
    assert [u["minutes"] for u in body] == [10, 20]


def test_cleanup_removes_only_expired(client, db):
    _insert(db, "old00001", minutes=-5)
    _insert(db, "new00001", minutes=5)
    r = client.delete("/api/cleanup")
    assert r.status_code == 204
    db.expire_all()
    assert [u.short_code for u in db.scalars(select(Url))] == ["new00001"]


def test_cors_allows_vercel_frontend(client):
    origin = "https://short-url-frontend-lime.vercel.app"
    r = client.options(
        "/api/shorten",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                 "Access-Control-Request-Headers": "content-type"},
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin


def test_cors_blocks_unknown_origin(client):
    r = client.post("/api/shorten", json={"url": "https://example.com"}, headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_swagger_docs_available(client):
    assert client.get("/docs").status_code == 200
    assert "/api/shorten" in client.get("/openapi.json").json()["paths"]


@pytest.mark.parametrize(
    "raw, user, password, expected",
    [
        ("jdbc:postgresql://host:5432/db", "u", "p", "postgresql+psycopg://u:p@host:5432/db"),
        ("postgres://u:p@host/db", None, None, "postgresql+psycopg://u:p@host/db"),
        ("postgresql://u:p@host:5432/db?sslmode=require", "x", "y",
         "postgresql+psycopg://u:p@host:5432/db?sslmode=require"),
        ("sqlite:///./local.db", None, None, "sqlite:///./local.db"),
    ],
)
def test_normalize_database_url(raw, user, password, expected):
    assert normalize_database_url(raw, user, password) == expected
