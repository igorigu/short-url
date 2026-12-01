import logging
from datetime import datetime
from http import HTTPStatus
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas import DATE_FORMAT
from app.short_code import ShortCodeGenerationError
from app.validators import InvalidUrlError

log = logging.getLogger("short_url")


class UrlNotFoundError(Exception):
    pass


class UrlExpiredError(Exception):
    pass


class StatsNotFoundError(Exception):
    pass


class RateLimitError(Exception):
    pass


class UnsafeUrlError(Exception):
    pass


def error_response(
    request: Request, status: int, message: str, errors: dict[str, str] | None = None
) -> JSONResponse:
    tz = ZoneInfo(request.app.state.settings.timezone)
    body: dict = {
        "path": request.url.path,
        "method": request.method,
        "status": status,
        "statusText": HTTPStatus(status).phrase,
        "message": message,
        "timestamp": datetime.now(tz).strftime(DATE_FORMAT),
    }
    if errors:
        body["errors"] = errors
    return JSONResponse(status_code=status, content=body)


def _field_message(error: dict) -> str:
    if error.get("type") == "missing":
        return "This field is required"
    ctx_error = (error.get("ctx") or {}).get("error")
    if ctx_error is not None:
        return str(ctx_error)
    return error.get("msg", "Invalid value")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        errors: dict[str, str] = {}
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", ()) if p != "body"]
            errors[".".join(loc) or "body"] = _field_message(err)
        log.warning("Validation error - URI: %s - %s", request.url.path, errors)
        return error_response(request, 400, "Validation error in fields", errors)

    @app.exception_handler(InvalidUrlError)
    async def _invalid_url(request: Request, exc: InvalidUrlError):
        log.warning("Invalid URL - URI: %s - %s", request.url.path, exc)
        return error_response(request, 400, str(exc))

    @app.exception_handler(UrlNotFoundError)
    async def _not_found(request: Request, exc: UrlNotFoundError):
        log.info("Not found - URI: %s - %s", request.url.path, exc)
        return error_response(request, 404, str(exc))

    @app.exception_handler(StatsNotFoundError)
    async def _stats_not_found(request: Request, exc: StatsNotFoundError):
        return error_response(request, 404, str(exc))

    @app.exception_handler(RateLimitError)
    async def _rate_limited(request: Request, exc: RateLimitError):
        log.warning("Rate limit reached - URI: %s", request.url.path)
        return error_response(request, 429, str(exc))

    @app.exception_handler(UnsafeUrlError)
    async def _unsafe(request: Request, exc: UnsafeUrlError):
        log.warning("Unsafe URL rejected - URI: %s", request.url.path)
        return error_response(request, 400, str(exc))

    @app.exception_handler(UrlExpiredError)
    async def _expired(request: Request, exc: UrlExpiredError):
        log.info("Expired - URI: %s - %s", request.url.path, exc)
        frontend_url = request.app.state.settings.frontend_url
        return RedirectResponse(f"{frontend_url}/expired", status_code=302)

    @app.exception_handler(ShortCodeGenerationError)
    async def _short_code(request: Request, exc: ShortCodeGenerationError):
        log.error("Short code generation failed - URI: %s", request.url.path)
        return error_response(request, 500, str(exc))

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        message = exc.detail if isinstance(exc.detail, str) else HTTPStatus(exc.status_code).phrase
        return error_response(request, exc.status_code, message)

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        log.exception("API Error - URI: %s", request.url.path)
        return error_response(request, 500, "An internal error occurred!")
