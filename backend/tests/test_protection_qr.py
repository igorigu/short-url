from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import routes, safety
from app.main import create_app
from app.models import Url

EXAMPLE = {"url": "https://example.com"}


def _client(settings) -> TestClient:
    return TestClient(create_app(settings), follow_redirects=False)


# ---------- Listagem protegida ----------

def test_listing_needs_the_admin_key_when_configured(settings):
    with _client(replace(settings, cron_secret="adm")) as c:
        c.post("/api/shorten", json=EXAMPLE)
        assert c.get("/api").status_code == 401
        assert c.get("/api", headers={"Authorization": "Bearer errada"}).status_code == 401
        r = c.get("/api", headers={"Authorization": "Bearer adm"})
        assert r.status_code == 200 and len(r.json()) == 1


def test_listing_is_closed_on_vercel_without_key(settings):
    with _client(replace(settings, on_vercel=True)) as c:
        assert c.get("/api").status_code == 401


# ---------- Limite por IP ----------

def test_rate_limit_per_ip(settings):
    s = replace(settings, on_vercel=True, cron_secret="x", shorten_limit_per_hour=2)
    with _client(s) as c:
        ip_a = {"x-real-ip": "200.1.1.1"}
        assert c.post("/api/shorten", json=EXAMPLE, headers=ip_a).status_code == 201
        assert c.post("/api/shorten", json=EXAMPLE, headers=ip_a).status_code == 201
        r = c.post("/api/shorten", json=EXAMPLE, headers=ip_a)
        assert r.status_code == 429
        assert "Limite de 2 links por hora" in r.json()["message"]
        # Outra pessoa continua podendo criar.
        assert c.post("/api/shorten", json=EXAMPLE, headers={"x-real-ip": "200.2.2.2"}).status_code == 201


def test_rate_limit_zero_disables(settings):
    with _client(replace(settings, shorten_limit_per_hour=0)) as c:
        for _ in range(5):
            assert c.post("/api/shorten", json=EXAMPLE).status_code == 201


def test_creator_ip_is_not_stored(settings):
    app = create_app(replace(settings, on_vercel=True, cron_secret="x"))
    with TestClient(app) as c:
        c.post("/api/shorten", json=EXAMPLE, headers={"x-real-ip": "200.1.1.1"})
        with app.state.session_factory() as db:
            creator = db.scalar(select(Url.creator_hash))
    assert creator and len(creator) == 32 and "200.1.1.1" not in creator


# ---------- Safe Browsing ----------

def test_unsafe_link_is_rejected(settings, monkeypatch):
    calls = []

    def fake_post(url, payload, timeout):
        calls.append(payload["threatInfo"]["threatEntries"][0]["url"])
        return {"matches": [{"threatType": "SOCIAL_ENGINEERING"}]}

    monkeypatch.setattr(safety, "_post", fake_post)
    with _client(replace(settings, safe_browsing_api_key="k")) as c:
        r = c.post("/api/shorten", json={"url": "golpe.example.com/login"})
    assert r.status_code == 400
    assert "perigoso" in r.json()["message"]
    assert calls == ["http://golpe.example.com/login"]


def test_safe_link_passes_and_failures_do_not_block(settings, monkeypatch):
    monkeypatch.setattr(safety, "_post", lambda *a: {})
    with _client(replace(settings, safe_browsing_api_key="k")) as c:
        assert c.post("/api/shorten", json=EXAMPLE).status_code == 201

    def broken(*a):
        raise TimeoutError

    monkeypatch.setattr(safety, "_post", broken)
    with _client(replace(settings, safe_browsing_api_key="k")) as c:
        assert c.post("/api/shorten", json=EXAMPLE).status_code == 201


def test_without_key_safe_browsing_is_not_called(settings, monkeypatch):
    def fail(*a):
        raise AssertionError("não deveria consultar o Google")

    monkeypatch.setattr(safety, "_post", fail)
    with _client(settings) as c:
        assert c.post("/api/shorten", json=EXAMPLE).status_code == 201


# ---------- Link curto no endereço do site ----------

def test_public_base_url_gives_short_link_on_the_site(settings):
    with _client(replace(settings, public_base_url="https://site.test")) as c:
        body = c.post("/api/shorten", json=EXAMPLE).json()
        assert body["shortUrl"] == f"https://site.test/{body['shortCode']}"
        stats = c.get(f"/api/{body['shortCode']}/stats", params={"key": body["statsKey"]}).json()
        assert stats["shortUrl"] == body["shortUrl"]


def test_without_public_base_url_link_uses_the_api(client):
    body = client.post("/api/shorten", json=EXAMPLE).json()
    assert body["shortUrl"] == f"http://testserver/api/{body['shortCode']}"


# ---------- QR Code ----------

@pytest.fixture
def link(client):
    return client.post("/api/shorten", json=EXAMPLE).json()


def test_qr_svg_and_png(client, link):
    svg = client.get(f"/api/{link['shortCode']}/qr")
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")
    assert b"<svg" in svg.content
    png = client.get(f"/api/{link['shortCode']}/qr", params={"format": "png", "download": "true"})
    assert png.headers["content-type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")
    assert f'filename="qrcode-{link["shortCode"]}.png"' in png.headers["content-disposition"]


def test_qr_points_to_the_short_link_marked_as_qr(client, link, monkeypatch):
    seen = []
    real = routes.segno.make
    monkeypatch.setattr(routes.segno, "make", lambda content, **kw: seen.append(content) or real(content, **kw))
    client.get(f"/api/{link['shortCode']}/qr")
    assert seen == [f"{link['shortUrl']}?via=qr"]


def test_qr_unknown_code_is_404(client):
    assert client.get("/api/naoexiste/qr").status_code == 404
    assert client.get("/api/naoexiste/qr", params={"format": "gif"}).status_code == 400


def test_clicks_from_qr_show_as_qr_code_source(client, link):
    ua = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile Safari/604.1"}
    code = link["shortCode"]
    client.get(f"/api/{code}", params={"via": "qr"}, headers=ua)
    client.get(f"/api/{code}", params={"via": "qr"}, headers=ua)
    client.get(f"/api/{code}", params={"via": "outra-coisa"}, headers=ua)
    stats = client.get(f"/api/{code}/stats", params={"key": link["statsKey"]}).json()
    sources = {item["name"]: item["clicks"] for item in stats["referrers"]}
    assert sources == {"QR Code": 2, "Direto": 1}
