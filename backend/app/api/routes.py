"""HTTP routes: health, readiness, demo scenario listing and analysis creation."""

from __future__ import annotations

import asyncio
import hashlib
import hmac

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.agents.assistant import AssistantAnswer, AssistantRequest, answer_question
from app.agents.pipeline import run_analysis
from app.config import APP_VERSION, get_settings
from app.extraction import ExtractionDraft, extract_from_images
from app.providers.fixtures import load_scenarios
from app.providers.registry import (
    ai_allowance,
    assistant_providers,
    assistant_verifier,
    exhausted_budget,
    fixture_providers,
    live_providers,
    provider_status,
    vision_provider,
)
from app.risk.engine import RULESET_VERSION
from app.schemas.report import (
    AnalysisReport,
    AnalysisRequest,
    DemoScenarioInfo,
    ErrorResponse,
    HealthResponse,
    ReadyResponse,
)
from app.security import turnstile
from app.security.uploads import MAX_IMAGE_BYTES, UploadRejected, sanitize_image

router = APIRouter()
# Explicit descriptions: FastAPI otherwise uses http.HTTPStatus phrases, which differ between Python versions
# (e.g. 413 "Request Entity Too Large" vs "Content Too Large"; 422 "Unprocessable Entity" vs "Unprocessable
# Content"), making the committed OpenAPI file runtime-dependent (external review finding).
_ERROR_DESCRIPTIONS = {
    400: "Bad request",
    404: "Unknown demo scenario or path",
    413: "Request body too large",
    422: "Validation error",
    429: "Rate limited",
    500: "Internal error",
    504: "Analysis deadline exceeded",
}
_ERRORS = {code: {"model": ErrorResponse, "description": d} for code, d in _ERROR_DESCRIPTIONS.items()}


def beta_access_ok(digests: str | None, code: str | None) -> bool:
    """P-4: constant-time comparison of SHA-256(code) against the configured digests. No digests = no beta gate."""
    if not digests:
        return True
    if not code or len(code) > 128:
        return False
    got = hashlib.sha256(code.strip().encode("utf-8")).hexdigest()
    ok = False
    for d in digests.split(","):
        ok |= hmac.compare_digest(got, d)
    return ok


async def _bot_check(request: Request, consent: bool) -> JSONResponse | None:
    """If Turnstile is configured, AI-consented requests must carry a valid single-use token. Requests without AI
    consent never need one. Returns an error response, or None when the request may proceed."""
    if not consent:
        return None
    state = request.scope.get("state", {})
    if not beta_access_ok(get_settings().ai_beta_code_sha256, request.headers.get("x-beta-access")):
        return JSONResponse(
            status_code=403,
            content={
                "error": {
                    "code": "beta_access_required",
                    "request_id": state.get("request_id"),
                    "message": "AI features are in a private beta. Enter a valid beta access code, or untick AI "
                    "consent to run the checks without AI.",
                }
            },
        )
    secret = get_settings().turnstile_secret_key
    if secret is None:
        return None
    if await turnstile.verify(
        secret.get_secret_value(), request.headers.get("x-turnstile-token"), state.get("client_key")
    ):
        return None
    return JSONResponse(
        status_code=403,
        content={
            "error": {
                "code": "verification_required",
                "request_id": state.get("request_id"),
                "message": "Please complete the human-verification check to use AI features, or untick AI consent to "
                "run the checks without AI.",
            }
        },
    )


@router.get("/health", response_model=HealthResponse, tags=["ops"])
async def health() -> HealthResponse:
    """Liveness: the process is up."""
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadyResponse, tags=["ops"])
async def ready() -> ReadyResponse:
    """Readiness: configuration loads and fixtures validate. Reports which real providers are configured
    (in Phase 1: none — LIVE analyses return UNKNOWN for record-based checks)."""
    settings = get_settings()
    status = "ready"
    try:
        load_scenarios()
    except Exception:  # noqa: BLE001
        status = "degraded"
    return ReadyResponse(
        status=status,
        version=APP_VERSION,
        ruleset_version=RULESET_VERSION,
        demo_scenarios_enabled=settings.demo_scenarios_enabled,
        providers=provider_status(),
    )


@router.get("/api/v1/demo-scenarios", response_model=list[DemoScenarioInfo], tags=["analyses"])
async def demo_scenarios() -> list[DemoScenarioInfo]:
    if not get_settings().demo_scenarios_enabled:
        return []
    return [
        DemoScenarioInfo(id=s.id, title=s.title, description=s.description)
        for s in load_scenarios().values()
        if s.ui_visible
    ]


@router.post("/api/v1/analyses", response_model=AnalysisReport, responses=_ERRORS, tags=["analyses"])
async def create_analysis(body: AnalysisRequest, request: Request) -> AnalysisReport | JSONResponse:
    """Run an analysis. Either `demo_scenario` (a labelled demonstration using fictional data and its own
    pre-defined inputs) or `listing` (a LIVE analysis using only configured real providers)."""
    settings = get_settings()
    rid = request.scope.get("state", {}).get("request_id")
    if body.demo_scenario is not None:
        scenario = load_scenarios().get(body.demo_scenario) if settings.demo_scenarios_enabled else None
        if scenario is None:
            return JSONResponse(
                status_code=404,
                content={
                    "error": {
                        "code": "unknown_demo_scenario",
                        "message": "That demonstration scenario does not exist.",
                        "request_id": rid,
                    }
                },
            )
        return await run_analysis(
            scenario.input,
            fixture_providers(scenario),
            demo_scenario=scenario.id,
            engine_timeout_s=settings.engine_timeout_s,
        )
    assert body.listing is not None
    consent = body.listing.consent_external_ai
    if (denied := await _bot_check(request, consent)) is not None:
        return denied
    over = consent and not ai_allowance(request.scope.get("state", {}).get("client_key"))
    providers = live_providers(exhausted_budget() if over else None, consent=consent)
    try:  # overall deadline: a timed-out request returns an error, never a partial report
        return await asyncio.wait_for(
            run_analysis(body.listing, providers, demo_scenario=None, engine_timeout_s=settings.engine_timeout_s),
            timeout=settings.analysis_deadline_s,
        )
    except TimeoutError:
        return JSONResponse(
            status_code=504,
            content={
                "error": {
                    "code": "analysis_timeout",
                    "request_id": rid,
                    "message": "The analysis took too long and was stopped. "
                    "No partial result is shown; please try again.",
                }
            },
        )


@router.post("/api/v1/extractions", response_model=ExtractionDraft, responses=_ERRORS, tags=["analyses"])
async def create_extraction(
    request: Request,
    consent_external_ai: bool = Form(
        False,
        description="Explicit consent to send the images to Cloudflare Workers "
        "AI for reading. Without it nothing is sent to a model.",
    ),
    listing_screenshots: list[UploadFile] = File(default_factory=list),
    chat_screenshots: list[UploadFile] = File(default_factory=list),
    photos: list[UploadFile] = File(default_factory=list),
) -> ExtractionDraft | JSONResponse:
    """Read screenshots into a REVIEWABLE draft. Images are sanitized (type by content, pixel limits, metadata
    stripped, resized), processed in memory and never stored. The draft is not an analysis: the user must confirm
    the fields and then call /api/v1/analyses."""
    settings = get_settings()
    rid = request.scope.get("state", {}).get("request_id")
    groups = [("listing_screenshot", listing_screenshots), ("chat_screenshot", chat_screenshots), ("photo", photos)]
    total = sum(len(g) for _, g in groups)
    if total == 0 or total > settings.max_images_per_analysis:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "request_id": rid,
                    "message": f"Upload between 1 and {settings.max_images_per_analysis} images.",
                }
            },
        )
    accepted, rejected = [], []
    for kind, files in groups:
        for i, f in enumerate(files, start=1):
            data = await f.read(MAX_IMAGE_BYTES + 1)
            try:  # decoding is CPU-bound: run it off the event loop (review L13)
                accepted.append((kind, await run_in_threadpool(sanitize_image, data)))
            except UploadRejected as e:
                rejected.append(f"{kind} {i}: {e}")
    if (denied := await _bot_check(request, consent_external_ai and bool(accepted))) is not None:
        return denied
    over = consent_external_ai and bool(accepted) and not ai_allowance(request.scope.get("state", {}).get("client_key"))
    vision = vision_provider(exhausted_budget() if over else None) if consent_external_ai else None
    return await extract_from_images(accepted, vision, consent_external_ai, rejected)


@router.post("/api/v1/assistant", response_model=AssistantAnswer, responses=_ERRORS, tags=["assistant"])
async def ask_assistant(body: AssistantRequest, request: Request) -> AssistantAnswer | JSONResponse:
    """Open-ended rental-safety question. Supervisor Agent routes (native tool calling); Rental Guidance Agent answers
    from retrieved authoritative passages with validated citations. Without `consent_external_ai` nothing is sent to
    a model: deterministic routing and cited excerpts only. Never changes a report's verdict."""
    settings = get_settings()
    rid = request.scope.get("state", {}).get("request_id")
    if (denied := await _bot_check(request, body.consent_external_ai)) is not None:
        return denied
    over = body.consent_external_ai and not ai_allowance(request.scope.get("state", {}).get("client_key"))
    tools, text, retr, _budget = assistant_providers(body.consent_external_ai, exhausted_budget() if over else None)
    verifier = assistant_verifier(_budget, body.consent_external_ai)
    try:
        return await asyncio.wait_for(
            answer_question(body, tool_provider=tools, text_provider=text, retriever=retr, verifier=verifier),
            timeout=settings.analysis_deadline_s,
        )
    except TimeoutError:
        return JSONResponse(
            status_code=504,
            content={
                "error": {
                    "code": "assistant_timeout",
                    "request_id": rid,
                    "message": "The assistant took too long. Please try again.",
                }
            },
        )
