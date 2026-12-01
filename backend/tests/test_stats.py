from datetime import datetime, timedelta

import pandas as pd
import pytest
from sqlalchemy import create_engine, inspect, select, text

from app.database import run_migrations
from app.models import Click, Url
from app.services import now_local
from app.stats import COLUMNS, build_stats, enrich

CHROME_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SAFARI_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
FIREFOX_LINUX = "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"
SAMSUNG_TABLET = "Mozilla/5.0 (Linux; Android 14; SM-X200) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/26.0 Chrome/122.0 Safari/537.36"
EDGE_MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36 Edg/131.0"
WHATSAPP = "WhatsApp/2.23.20.0"


def test_enrich_classifies_user_agents():
    df = pd.DataFrame(
        [(datetime(2026, 1, 1), None, ua) for ua in
         [CHROME_WIN, SAFARI_IPHONE, FIREFOX_LINUX, SAMSUNG_TABLET, EDGE_MAC, WHATSAPP, None]],
        columns=COLUMNS[:3],
    )
    out = enrich(df)
    assert out["browser"].tolist()[:5] == ["Chrome", "Safari", "Firefox", "Samsung Internet", "Edge"]
    assert out["os"].tolist()[:5] == ["Windows", "iOS", "Linux", "Android", "macOS"]
    assert out["device"].tolist()[:5] == ["Computador", "Celular", "Computador", "Tablet", "Computador"]
    assert out["is_bot"].tolist() == [False] * 5 + [True, True]


def test_build_stats_aggregates_by_day_hour_and_source():
    created = datetime(2026, 1, 1, 8, 0)
    now = datetime(2026, 1, 4, 23, 0)
    df = pd.DataFrame(
        [
            (datetime(2026, 1, 1, 10, 5), "https://www.google.com/search?q=x", CHROME_WIN),
            (datetime(2026, 1, 1, 10, 40), None, SAFARI_IPHONE),
            (datetime(2026, 1, 3, 15, 0), "https://instagram.com/p/1", SAFARI_IPHONE),
            (datetime(2026, 1, 3, 15, 1), None, WHATSAPP),
        ],
        columns=COLUMNS[:3],
    )
    s = build_stats(df, created, created + timedelta(days=7), now)

    assert s["totalClicks"] == 3
    assert s["botClicks"] == 1
    assert s["firstClickAt"] == "01-01-2026 10:05:00"
    assert s["lastClickAt"] == "03-01-2026 15:00:00"
    assert s["peakHour"] == 10
    assert s["averagePerDay"] == 0.75
    assert s["clicksByDay"] == [
        {"date": "2026-01-01", "clicks": 2, "visitors": 2},
        {"date": "2026-01-02", "clicks": 0, "visitors": 0},
        {"date": "2026-01-03", "clicks": 1, "visitors": 1},
        {"date": "2026-01-04", "clicks": 0, "visitors": 0},
    ]
    assert len(s["clicksByHour"]) == 24
    assert s["clicksByHour"][10] == {"hour": 10, "clicks": 2}
    assert s["devices"] == [
        {"name": "Celular", "clicks": 2, "percent": 66.7},
        {"name": "Computador", "clicks": 1, "percent": 33.3},
    ]
    assert {r["name"] for r in s["referrers"]} == {"google.com", "instagram.com", "Direto"}


def test_build_stats_without_clicks():
    created = datetime(2026, 1, 1, 8, 0)
    s = build_stats(pd.DataFrame(columns=COLUMNS), created, created + timedelta(days=1), created)
    assert s["totalClicks"] == 0
    assert s["firstClickAt"] is None and s["peakHour"] is None
    assert s["clicksByDay"] == [{"date": "2026-01-01", "clicks": 0, "visitors": 0}]
    assert sum(h["clicks"] for h in s["clicksByHour"]) == 0
    assert s["devices"] == s["browsers"] == s["referrers"] == []


def test_chart_is_capped_at_90_days():
    created = datetime(2025, 1, 1)
    s = build_stats(pd.DataFrame(columns=COLUMNS), created, created + timedelta(days=365), datetime(2025, 12, 1))
    assert len(s["clicksByDay"]) == 90
    assert s["clicksByDay"][-1]["date"] == "2025-12-01"


def _create(client, url="https://example.com"):
    return client.post("/api/shorten", json={"url": url}).json()


def test_redirect_records_click_and_stats_show_it(client):
    link = _create(client)
    code, key = link["shortCode"], link["statsKey"]

    client.get(f"/api/{code}", headers={"User-Agent": SAFARI_IPHONE, "Referer": "https://www.instagram.com/"})
    client.get(f"/api/{code}", headers={"User-Agent": CHROME_WIN})
    client.get(f"/api/{code}", headers={"User-Agent": WHATSAPP})

    r = client.get(f"/api/{code}/stats", params={"key": key})
    assert r.status_code == 200
    s = r.json()
    assert s["originalUrl"] == "https://example.com"
    assert s["shortUrl"] == link["shortUrl"]
    assert s["expired"] is False
    assert s["totalClicks"] == 2
    assert s["botClicks"] == 1
    assert sum(d["clicks"] for d in s["clicksByDay"]) == 2
    assert {d["name"] for d in s["devices"]} == {"Celular", "Computador"}
    assert {d["name"] for d in s["referrers"]} == {"instagram.com", "Direto"}


@pytest.mark.parametrize("key", ["errada", ""])
def test_stats_with_wrong_key_returns_404(client, key):
    code = _create(client)["shortCode"]
    r = client.get(f"/api/{code}/stats", params={"key": key})
    assert r.status_code == 404
    assert r.json()["message"] == "Statistics not found for this link"


def test_stats_without_key_returns_400(client):
    code = _create(client)["shortCode"]
    assert client.get(f"/api/{code}/stats").status_code == 400


def test_stats_of_unknown_code_returns_404(client):
    assert client.get("/api/naoexiste/stats", params={"key": "x"}).status_code == 404


def test_expired_link_does_not_count_click(client, db):
    link = _create(client)
    url = db.scalar(select(Url).where(Url.short_code == link["shortCode"]))
    url.expires_at = now_local("America/Sao_Paulo") - timedelta(minutes=1)
    db.commit()

    assert client.get(f"/api/{link['shortCode']}").status_code == 302
    s = client.get(f"/api/{link['shortCode']}/stats", params={"key": link["statsKey"]}).json()
    assert s["expired"] is True
    assert s["totalClicks"] == 0


def test_cleanup_also_removes_clicks_of_expired_links(client, db):
    old, new = _create(client), _create(client)
    client.get(f"/api/{old['shortCode']}", headers={"User-Agent": CHROME_WIN})
    client.get(f"/api/{new['shortCode']}", headers={"User-Agent": CHROME_WIN})

    url = db.scalar(select(Url).where(Url.short_code == old["shortCode"]))
    url.expires_at = now_local("America/Sao_Paulo") - timedelta(minutes=1)
    db.commit()

    assert client.delete("/api/cleanup").status_code == 204
    db.expire_all()
    assert db.scalar(select(Url).where(Url.short_code == old["shortCode"])) is None
    assert len(db.scalars(select(Click)).all()) == 1


def test_link_created_before_stats_has_no_stats(client, db):
    now = now_local("America/Sao_Paulo")
    db.add(Url(original_url="https://a.com", short_code="antigo01", created_at=now,
               expires_at=now + timedelta(days=1), stats_token=None))
    db.commit()
    assert client.get("/api/antigo01").status_code == 302
    assert client.get("/api/antigo01/stats", params={"key": ""}).status_code == 404


def test_migration_adds_stats_token_to_existing_table(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE tb_urls (id INTEGER PRIMARY KEY, original_url VARCHAR(2048) NOT NULL,"
            " short_code VARCHAR(255) NOT NULL UNIQUE, expires_at TIMESTAMP NOT NULL,"
            " created_at TIMESTAMP NOT NULL)"
        ))
        conn.execute(text(
            "INSERT INTO tb_urls VALUES (1, 'https://a.com', 'abc', '2030-01-01 00:00:00', '2026-01-01 00:00:00')"
        ))

    run_migrations(engine)
    run_migrations(engine)

    insp = inspect(engine)
    assert "stats_token" in {c["name"] for c in insp.get_columns("tb_urls")}
    assert "tb_clicks" in insp.get_table_names()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT short_code FROM tb_urls")).scalar() == "abc"
    engine.dispose()
