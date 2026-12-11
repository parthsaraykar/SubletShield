"""FastAPI application factory.

ASGI stack (outermost first): CORS -> SecurityMiddleware (request id, rate limit, body limit, headers,
access log) -> FastAPI (validation, routes, structured error handlers).
CORS is outermost so that browser clients can read 413/429 error bodies.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp

from app.api.routes import router
from app.config import APP_VERSION, Settings, get_settings
from app.security.middleware import SecurityMiddleware, SlidingWindowLimiter
from app.security.uploads import MAX_IMAGE_BYTES

log = logging.getLogger("subletshield")


def _rid(request: Request) -> str | None:
    return request.scope.get("state", {}).get("request_id")


def _err(status: int, code: str, message: str, request: Request, fields: list[dict[str, str]] | None = None):
    detail: dict = {"code": code, "message": message, "request_id": _rid(request)}
    if fields is not None:
        detail["fields"] = fields
    return JSONResponse(status_code=status, content={"error": detail})


@asynccontextmanager
async def _lifespan(app: FastAPI):
    yield
    from app.providers.registry import aclose_all

    await aclose_all()  # close shared HTTP clients (no connection leaks)


def create_fastapi(settings: Settings) -> FastAPI:
    api = FastAPI(title="SubletShield API", version=APP_VERSION, lifespan=_lifespan,
                  description="Rental scam risk screening. Phase 1 foundation: demonstration scenarios and a "
                              "fail-closed LIVE path.")
    api.include_router(router)

    @api.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        # Report field locations and messages only — never echo submitted values.
        fields = [{"field": ".".join(str(p) for p in e.get("loc", []) if p != "body"),
                   "message": str(e.get("msg", "invalid"))[:200]} for e in exc.errors()][:20]
        return _err(422, "validation_error", "Some fields are invalid.", request, fields)

    @api.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return _err(exc.status_code, code, "Not found." if exc.status_code == 404 else "Request not allowed.",
                    request)

    @api.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.error("unhandled error type=%s rid=%s", type(exc).__name__, _rid(request))
        return _err(500, "internal_error", "Something went wrong. Please try again.", request)

    return api


def create_app(settings: Settings | None = None) -> ASGIApp:
    settings = settings or get_settings()
    api = create_fastapi(settings)
    secured = SecurityMiddleware(api, max_body_bytes=settings.max_body_bytes,
                                 limiter=SlidingWindowLimiter(settings.rate_limit_per_minute),
                                 rate_limited_paths=("/api/v1/analyses", "/api/v1/extractions", "/api/v1/assistant"),
                                 trust_forwarded_for=settings.trust_forwarded_for,
                                 client_ip_header=settings.trusted_client_ip_header,
                                 path_body_limits={"/api/v1/extractions":
                                                   settings.max_images_per_analysis * MAX_IMAGE_BYTES + 1_000_000},
                                 path_slots={"/api/v1/extractions": settings.max_concurrent_uploads,
                                             "/api/v1/analyses": settings.max_concurrent_ai_requests,
                                             "/api/v1/assistant": settings.max_concurrent_ai_requests},
                                 path_timeouts={"/api/v1/extractions": settings.upload_timeout_s})
    return CORSMiddleware(secured, allow_origins=settings.cors_origin_list(), allow_methods=["GET", "POST"],
                          allow_headers=["content-type", "x-turnstile-token", "x-beta-access"],
                          expose_headers=["x-request-id"], max_age=600)


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
# Privacy (activation-phase finding): httpx/httpcore log every outbound request URL at INFO, which would write
# user-entered addresses (Boston query strings) and the Cloudflare account id into server logs. Warnings only.
for _noisy in ("httpx", "httpcore"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
app = create_app()
