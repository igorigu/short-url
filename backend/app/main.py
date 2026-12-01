import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import sessionmaker

from app import models
from app.config import Settings
from app.database import build_engine, run_migrations
from app.errors import register_exception_handlers
from app.routes import router
from app.services import remove_expired_urls_job

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = build_engine(settings.database_url)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        run_migrations(engine)
        scheduler = None
        if settings.enable_scheduler:
            scheduler = BackgroundScheduler(timezone=settings.timezone)
            scheduler.add_job(
                remove_expired_urls_job,
                CronTrigger(minute=0),
                args=[session_factory, settings],
                id="remove-expired-urls",
            )
            scheduler.start()
        yield
        if scheduler:
            scheduler.shutdown(wait=False)
        engine.dispose()

    app = FastAPI(
        title="Short URL API",
        version="2.0",
        description="API para criar e gerenciar URLs encurtadas",
        contact={"name": "Igor Abreu", "email": "igorabreu.dev@gmail.com"},
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.session_factory = session_factory

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE", "PUT"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(router)

    @app.get("/", response_class=PlainTextResponse, include_in_schema=False)
    def home():
        return "Welcome to the Short URL Service!"

    return app


# Instância usada pela Vercel e por `uvicorn app.main:app`. Lê a configuração do ambiente.
app = create_app()
