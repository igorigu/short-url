from datetime import date, datetime, timedelta
from io import BytesIO

import pandas as pd
import pytest
from openpyxl import load_workbook
from sqlalchemy import create_engine, inspect, select, text

from app.database import run_migrations
from app.models import Click, Url
from app.services import now_local
from app.stats import COLUMNS, build_stats
from app.visitors import visitor_hash

CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
WHATSAPP = "WhatsApp/2.23.20.0"
SECRET = "segredo-de-teste"


def test_visitor_hash_is_stable_within_the_day():
    day = date(2026, 1, 1)
    assert visitor_hash(SECRET, "200.1.2.3", CHROME, day) == visitor_hash(SECRET, "200.1.2.3", CHROME, day)


@pytest.mark.parametrize("other", [
    (SECRET, "200.1.2.4", CHROME, date(2026, 1, 1)),
    (SECRET, "200.1.2.3", IPHONE, date(2026, 1, 1)),
    (SECRET, "200.1.2.3", CHROME, date(2026, 1, 2)),
    ("outro-segredo", "200.1.2.3", CHROME, date(2026, 1, 1)),
])
def test_visitor_hash_changes(other):
    assert visitor_hash(SECRET, "200.1.2.3", CHROME, date(2026, 1, 1)) != visitor_hash(*other)


def test_visitor_hash_does_not_contain_ip_and_needs_ip():
    h = visitor_hash(SECRET, "200.1.2.3", CHROME, date(2026, 1, 1))
    assert len(h) == 32
    assert "200.1.2.3" not in h
    assert visitor_hash(SECRET, None, CHROME, date(2026, 1, 1)) is None


def test_unique_visitors_count_people_per_day():
    day1, day2 = datetime(2026, 1, 1, 10), datetime(2026, 1, 2, 10)
    rows = [
        (day1, None, CHROME, "a"), (day1 + timedelta(minutes=5), None, CHROME, "a"),
        (day1, None, IPHONE, "b"),
        (day2, None, CHROME, "c"),
        (day2, None, WHATSAPP, "z"),
        (day2, None, CHROME, None),
    ]
    s = build_stats(pd.DataFrame(rows, columns=COLUMNS[:4]), datetime(2026, 1, 1), datetime(2026, 2, 1),
                    datetime(2026, 1, 2, 23))
    assert s["totalClicks"] == 5
    assert s["uniqueVisitors"] == 4
    assert s["clicksByDay"] == [
        {"date": "2026-01-01", "clicks": 3, "visitors": 2},
        {"date": "2026-01-02", "clicks": 2, "visitors": 2},
    ]


def _create(client):
    return client.post("/api/shorten", json={"url": "https://example.com/pagina"}).json()


def _stats(client, link):
    return client.get(f"/api/{link['shortCode']}/stats", params={"key": link["statsKey"]}).json()


def test_same_person_clicking_many_times_counts_once(client, db):
    link = _create(client)
    for _ in range(3):
        client.get(f"/api/{link['shortCode']}", headers={"User-Agent": CHROME})
    client.get(f"/api/{link['shortCode']}", headers={"User-Agent": IPHONE})

    s = _stats(client, link)
    assert s["totalClicks"] == 4
    assert s["uniqueVisitors"] == 2

    for c in db.scalars(select(Click)).all():
        assert c.visitor_hash and len(c.visitor_hash) == 32
        assert "testclient" not in (c.visitor_hash + (c.user_agent or "") + (c.referrer or ""))


def _report(client, link, key=None):
    return client.get(f"/api/{link['shortCode']}/report", params={"key": key or link["statsKey"]})


def test_report_downloads_xlsx_with_all_sheets(client):
    link = _create(client)
    for ua in (CHROME, CHROME, IPHONE, WHATSAPP):
        client.get(f"/api/{link['shortCode']}", headers={"User-Agent": ua, "Referer": "https://www.instagram.com/"})

    r = _report(client, link)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert f'filename="relatorio-{link["shortCode"]}-' in r.headers["content-disposition"]

    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Resumo", "Por dia", "Por horário", "Origem", "Aparelhos", "Todos os cliques"]

    summary = {row[0]: row[1] for row in wb["Resumo"].iter_rows(min_row=4, values_only=True) if row[0]}
    assert summary["Link curto"] == link["shortUrl"]
    assert summary["Destino"] == "https://example.com/pagina"
    assert summary["Cliques"] == 3
    assert summary["Pessoas diferentes (estimativa)"] == 2
    assert summary["Acessos automáticos ignorados"] == 1

    rows = list(wb["Todos os cliques"].iter_rows(values_only=True))
    assert rows[0] == ("Data e hora", "Dia da semana", "Origem", "Dispositivo", "Navegador",
                       "Sistema", "Pessoa", "Contado?")
    assert len(rows) == 5
    assert {r[6] for r in rows[1:]} == {"Pessoa 1", "Pessoa 2", "—"}
    assert all(r[2] == "instagram.com" for r in rows[1:])
    assert isinstance(rows[1][0], datetime)

    origem = list(wb["Origem"].iter_rows(values_only=True))
    assert origem[1] == ("instagram.com", 3, 1.0)

    per_day = list(wb["Por dia"].iter_rows(values_only=True))
    assert per_day[0] == ("Data", "Dia da semana", "Cliques", "Pessoas")
    assert per_day[-1][2:] == (3, 2)
    assert len(wb["Por dia"]._charts) == 1 and len(wb["Por horário"]._charts) == 1

    every_value = " ".join(str(v) for ws in wb for row in ws.iter_rows(values_only=True) for v in row if v)
    assert "testclient" not in every_value


def test_report_without_clicks(client):
    link = _create(client)
    r = _report(client, link)
    assert r.status_code == 200
    wb = load_workbook(BytesIO(r.content))
    assert wb["Todos os cliques"].max_row == 1
    summary = {row[0]: row[1] for row in wb["Resumo"].iter_rows(min_row=4, values_only=True) if row[0]}
    assert summary["Cliques"] == 0
    assert summary["Primeiro clique"] == "—"


def test_report_with_wrong_key_returns_404(client):
    link = _create(client)
    assert _report(client, link, key="errada").status_code == 404


def test_migration_adds_visitor_hash_to_existing_clicks_table(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'v1.db'}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE tb_urls (id INTEGER PRIMARY KEY, original_url VARCHAR(2048) NOT NULL,"
            " short_code VARCHAR(255) NOT NULL UNIQUE, expires_at TIMESTAMP NOT NULL,"
            " created_at TIMESTAMP NOT NULL, stats_token VARCHAR(64))"
        ))
        conn.execute(text(
            "CREATE TABLE tb_clicks (id INTEGER PRIMARY KEY, url_id INTEGER NOT NULL,"
            " clicked_at TIMESTAMP NOT NULL, referrer VARCHAR(2048), user_agent VARCHAR(512))"
        ))
        conn.execute(text("INSERT INTO tb_clicks VALUES (1, 1, '2026-01-01 10:00:00', NULL, 'x')"))

    run_migrations(engine)

    assert "visitor_hash" in {c["name"] for c in inspect(engine).get_columns("tb_clicks")}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM tb_clicks")).scalar() == 1
    engine.dispose()
