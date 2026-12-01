import os

# app.main cria a instância `app` ao ser importado (é o que a Vercel carrega).
# Nos testes ela usa um banco em memória; cada teste monta o próprio app abaixo.
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("VISITOR_HASH_SECRET", "segredo-de-teste")

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

FRONTEND = "http://front.test"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="sqlite://",
        frontend_url=FRONTEND,
        blacklisted_domains=["blocked.com", "malicious.com"],
        enable_scheduler=False,
    )


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app, follow_redirects=False) as c:
        yield c


@pytest.fixture
def db(app, client):
    with app.state.session_factory() as session:
        yield session
