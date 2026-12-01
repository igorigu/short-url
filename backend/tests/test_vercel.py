from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.main import create_app
from app.models import Click, Url


def _client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings), follow_redirects=False)


def _create_link(c: TestClient) -> str:
    return c.post("/api/shorten", json={"url": "https://example.com"}).json()["shortCode"]


@pytest.fixture
def vercel_settings(settings):
    return replace(settings, on_vercel=True, cron_secret="cron-secreto")


def test_settings_from_env_on_vercel(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("CRON_SECRET", "abc")
    monkeypatch.delenv("ENABLE_SCHEDULER", raising=False)
    s = Settings.from_env()
    assert s.on_vercel and s.cron_secret == "abc"
    assert s.enable_scheduler is False


def test_settings_from_env_outside_vercel(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("CRON_SECRET", raising=False)
    monkeypatch.delenv("ENABLE_SCHEDULER", raising=False)
    s = Settings.from_env()
    assert not s.on_vercel and s.cron_secret is None
    assert s.enable_scheduler is True


def test_module_exposes_app_for_vercel():
    from fastapi import FastAPI

    import app.main

    assert isinstance(app.main.app, FastAPI)


def test_cron_cleanup_needs_the_secret(vercel_settings):
    with _client(vercel_settings) as c:
        assert c.get("/api/cleanup").status_code == 401
        assert c.get("/api/cleanup", headers={"Authorization": "Bearer errado"}).status_code == 401
        assert c.delete("/api/cleanup").status_code == 401
        r = c.get("/api/cleanup", headers={"Authorization": "Bearer cron-secreto"})
        assert r.status_code == 200
        assert r.json() == {"removed": 0}


def test_cron_cleanup_removes_expired(vercel_settings):
    app = create_app(vercel_settings)
    with TestClient(app) as c:
        code = _create_link(c)
        with app.state.session_factory() as db:
            url = db.scalar(select(Url).where(Url.short_code == code))
            url.expires_at = url.created_at.replace(year=url.created_at.year - 1)
            db.commit()
        r = c.get("/api/cleanup", headers={"Authorization": "Bearer cron-secreto"})
        assert r.json() == {"removed": 1}


def test_cleanup_is_closed_on_vercel_without_secret(settings):
    with _client(replace(settings, on_vercel=True)) as c:
        assert c.get("/api/cleanup").status_code == 401


def test_cleanup_with_secret_outside_vercel(settings):
    with _client(replace(settings, cron_secret="x")) as c:
        assert c.delete("/api/cleanup").status_code == 401
        assert c.delete("/api/cleanup", headers={"Authorization": "Bearer x"}).status_code == 204


def _visitor_of_last_click(app) -> str | None:
    with app.state.session_factory() as db:
        return db.scalars(select(Click.visitor_hash).order_by(Click.id.desc())).first()


def test_on_vercel_ip_comes_from_x_real_ip(vercel_settings):
    app = create_app(vercel_settings)
    with TestClient(app, follow_redirects=False) as c:
        code = _create_link(c)
        ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/120.0"}
        c.get(f"/api/{code}", headers={**ua, "x-real-ip": "200.1.1.1"})
        first = _visitor_of_last_click(app)
        c.get(f"/api/{code}", headers={**ua, "x-real-ip": "200.2.2.2"})
        second = _visitor_of_last_click(app)
        c.get(f"/api/{code}", headers={**ua, "x-real-ip": "200.1.1.1"})
        third = _visitor_of_last_click(app)
    assert first and second and first != second
    assert third == first


def test_outside_vercel_forwarded_headers_are_ignored(settings):
    app = create_app(settings)
    with TestClient(app, follow_redirects=False) as c:
        code = _create_link(c)
        ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/120.0"}
        c.get(f"/api/{code}", headers={**ua, "x-real-ip": "200.1.1.1"})
        first = _visitor_of_last_click(app)
        c.get(f"/api/{code}", headers={**ua, "x-real-ip": "200.2.2.2"})
        second = _visitor_of_last_click(app)
    assert first == second
