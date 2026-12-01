from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Url
from app.report import XLSX_MEDIA_TYPE, build_report, report_filename
from app.schemas import DATE_FORMAT, ShortenResponse, StatsResponse, UrlRequest, UrlResponse
from app.services import UrlService

router = APIRouter(prefix="/api", tags=["URL"])


def get_service(request: Request, db: Session = Depends(get_db)) -> UrlService:
    return UrlService(db, request.app.state.settings)


def _base_url(request: Request) -> str:
    configured = request.app.state.settings.public_base_url
    return configured or str(request.base_url).rstrip("/")


def _short_url(request: Request, url: Url) -> str:
    return f"{_base_url(request)}/api/{url.short_code}"


def _to_response(request: Request, url: Url) -> UrlResponse:
    return UrlResponse(
        shortUrl=_short_url(request, url),
        expiresAt=url.expires_at.strftime(DATE_FORMAT),
        minutes=url.minutes,
    )


@router.get("", response_model=list[UrlResponse], summary="Lista todas as URLs encurtadas")
def list_urls(request: Request, service: UrlService = Depends(get_service)):
    return [_to_response(request, url) for url in service.list_all()]


@router.post(
    "/shorten",
    response_model=ShortenResponse,
    status_code=201,
    summary="Encurta uma URL",
    description="`minutes` é opcional. A resposta traz `statsKey`, a chave secreta "
    "para consultar as estatísticas do link. Ela só é mostrada aqui.",
    responses={400: {"description": "Requisição inválida"}},
)
def shorten_url(body: UrlRequest, request: Request, service: UrlService = Depends(get_service)):
    url = service.shorten(body.url, body.minutes)
    return ShortenResponse(
        **_to_response(request, url).model_dump(),
        shortCode=url.short_code,
        statsKey=url.stats_token,
    )


@router.delete("/cleanup", status_code=204, summary="Remove as URLs expiradas")
def cleanup(service: UrlService = Depends(get_service)):
    service.remove_expired()
    return Response(status_code=204)


@router.get(
    "/{short_code}/stats",
    response_model=StatsResponse,
    summary="Estatísticas de cliques do link",
    responses={404: {"description": "Link não existe ou chave inválida"}},
)
def stats(
    short_code: str,
    request: Request,
    key: str = Query(description="Chave secreta recebida ao criar o link (statsKey)"),
    service: UrlService = Depends(get_service),
):
    url, data = service.get_stats(short_code, key)
    return StatsResponse(
        shortUrl=_short_url(request, url),
        originalUrl=url.original_url,
        createdAt=url.created_at.strftime(DATE_FORMAT),
        expiresAt=url.expires_at.strftime(DATE_FORMAT),
        **data,
    )


@router.get(
    "/{short_code}/report",
    summary="Relatório das estatísticas em Excel (.xlsx)",
    response_class=Response,
    responses={
        200: {"content": {XLSX_MEDIA_TYPE: {}}, "description": "Planilha com resumo, cliques por dia, "
              "por horário, origem, aparelhos e a lista de todos os cliques"},
        404: {"description": "Link não existe ou chave inválida"},
    },
)
def report(
    short_code: str,
    request: Request,
    key: str = Query(description="Chave secreta recebida ao criar o link (statsKey)"),
    service: UrlService = Depends(get_service),
):
    url, clicks, now = service.get_clicks(short_code, key)
    content = build_report(url, _short_url(request, url), clicks, now)
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{report_filename(url, now)}"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/{short_code}",
    status_code=302,
    response_class=RedirectResponse,
    summary="Redireciona para a URL original e conta o clique",
    responses={
        302: {"description": "Redireciona para a URL original (ou para /expired no frontend se expirou)"},
        404: {"description": "Código não existe"},
    },
)
def redirect(short_code: str, request: Request, service: UrlService = Depends(get_service)):
    original = service.resolve_and_count(
        short_code,
        referrer=request.headers.get("referer"),
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )
    return RedirectResponse(original, status_code=302)
