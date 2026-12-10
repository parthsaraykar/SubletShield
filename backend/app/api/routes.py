"""HTTP routes: health, readiness, demo scenario listing and analysis creation."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.agents.pipeline import run_analysis
from app.config import APP_VERSION, get_settings
from app.providers.fixtures import load_scenarios
from app.providers.registry import fixture_providers, live_providers, provider_status
from app.risk.engine import RULESET_VERSION
from app.schemas.report import (
    AnalysisReport,
    AnalysisRequest,
    DemoScenarioInfo,
    ErrorResponse,
    HealthResponse,
    ReadyResponse,
)

router = APIRouter()
# Explicit descriptions: FastAPI otherwise uses http.HTTPStatus phrases, which differ between Python versions
# (e.g. 413 "Request Entity Too Large" vs "Content Too Large"; 422 "Unprocessable Entity" vs "Unprocessable
# Content"), making the committed OpenAPI file runtime-dependent (external review finding).
_ERROR_DESCRIPTIONS = {400: "Bad request", 404: "Unknown demo scenario or path", 413: "Request body too large",
                       422: "Validation error", 429: "Rate limited", 500: "Internal error"}
_ERRORS = {code: {"model": ErrorResponse, "description": d} for code, d in _ERROR_DESCRIPTIONS.items()}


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
    return ReadyResponse(status=status, version=APP_VERSION, ruleset_version=RULESET_VERSION,
                         demo_scenarios_enabled=settings.demo_scenarios_enabled, providers=provider_status())


@router.get("/api/v1/demo-scenarios", response_model=list[DemoScenarioInfo], tags=["analyses"])
async def demo_scenarios() -> list[DemoScenarioInfo]:
    if not get_settings().demo_scenarios_enabled:
        return []
    return [DemoScenarioInfo(id=s.id, title=s.title, description=s.description)
            for s in load_scenarios().values() if s.ui_visible]


@router.post("/api/v1/analyses", response_model=AnalysisReport, responses=_ERRORS, tags=["analyses"])
async def create_analysis(body: AnalysisRequest, request: Request) -> AnalysisReport | JSONResponse:
    """Run an analysis. Either `demo_scenario` (a labelled demonstration using fictional data and its own
    pre-defined inputs) or `listing` (a LIVE analysis using only configured real providers)."""
    settings = get_settings()
    rid = request.scope.get("state", {}).get("request_id")
    if body.demo_scenario is not None:
        scenario = load_scenarios().get(body.demo_scenario) if settings.demo_scenarios_enabled else None
        if scenario is None:
            return JSONResponse(status_code=404, content={"error": {
                "code": "unknown_demo_scenario", "message": "That demonstration scenario does not exist.",
                "request_id": rid}})
        return await run_analysis(scenario.input, fixture_providers(scenario), demo_scenario=scenario.id,
                                  engine_timeout_s=settings.engine_timeout_s)
    assert body.listing is not None
    return await run_analysis(body.listing, live_providers(), demo_scenario=None,
                              engine_timeout_s=settings.engine_timeout_s)

