"""LangGraph investigation workflow (Phase 2.5).

This is a FIXED, controlled workflow with conditional routing — not an unrestricted autonomous agent. The model
never chooses which code runs; routing is decided by deterministic planning from the validated inputs.

    START → validate_submission → extract → validate_extraction → plan_investigation
          ─┬→ check_property → check_landlord ─┐
           ├→ check_rent           (if applicable) ┤
           ├→ check_conversation   (if applicable) ├→ aggregate (deferred join) → assess_risk
           └→ check_image          (if applicable) ┘       → retrieve_guidance → explain → finalize → END

Every node appends a TraceEvent (node, status, duration, short non-sensitive detail). No user text, no model
reasoning, no conversation content is written to the trace or to logs. Graph steps are bounded by
`recursion_limit` (MAX_GRAPH_STEPS); exceeding it raises GraphRecursionError (never a silent partial report).
Checks skipped by planning are filled in during aggregation by the same engines' missing-input paths (no I/O),
so skipped work is always reported as UNKNOWN/NOT_APPLICABLE, never PASSED.
"""

from __future__ import annotations

import asyncio
import operator
import time
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents import explainer, report_builder
from app.retrieval.knowledge import retrieve_guidance
from app.risk import aggregate as agg
from app.risk.engine import RULESET_VERSION, RiskInputs, assess
from app.schemas.checks import ConversationResult, ImageResult, LandlordResult, PropertyResult, RentResult
from app.schemas.enums import AnalysisMode
from app.schemas.report import DEMONSTRATION_NOTICE, AnalysisReport, Checks, InputSummary, TraceEvent
from app.tools.engines import conversation, image, landlord, property, rent
from app.tools.engines.common import EngineContext

MAX_GRAPH_STEPS = 30


class InvestigationState(TypedDict, total=False):
    # inputs
    listing: Any
    providers: Any
    demo_scenario: str | None
    engine_timeout_s: float
    images: list[bytes]
    ctx: EngineContext
    # working state
    extracted: Any
    plan: dict[str, bool]
    property: PropertyResult
    landlord: LandlordResult
    rent: RentResult
    conversation: ConversationResult
    image: ImageResult
    checks: Checks
    contradictions: list
    completeness: Any
    verdict: Any
    fired: list
    guidance: list
    guidance_limitations: list[str]
    explanation: str
    explanation_source: str
    report: AnalysisReport
    trace: Annotated[list[TraceEvent], operator.add]


def _ev(node: str, t0: float, status: str = "COMPLETED", detail: str = "") -> list[TraceEvent]:
    return [
        TraceEvent(
            node=node, status=status, duration_ms=round((time.perf_counter() - t0) * 1000, 1), detail=detail[:200]
        )
    ]


def _ai_timeout(s: InvestigationState) -> float:
    from app.config import get_settings

    return max(s["engine_timeout_s"], get_settings().ai_stage_timeout_s)


def _check_detail(r) -> str:
    return f"status={r.status.value} availability={r.availability.value} evidence={len(r.evidence)}"


# ---- nodes -------------------------------------------------------------------------------------------------
async def validate_submission(s: InvestigationState) -> dict:
    t0 = time.perf_counter()
    fixture = s["providers"].mode == AnalysisMode.FIXTURE
    if fixture != (s.get("demo_scenario") is not None):
        raise ValueError("fixture providers are only valid for an explicitly selected demo scenario")
    return {
        "ctx": EngineContext(fixture=fixture),
        "trace": _ev("validate_submission", t0, detail=f"mode={s['providers'].mode.value}"),
    }


async def extract_node(s: InvestigationState) -> dict:
    from app.agents.pipeline import extract

    t0 = time.perf_counter()
    x = extract(s["listing"])
    return {
        "extracted": x,
        "trace": _ev("extract", t0, detail=f"method={x.extraction_method.value} turns={len(x.turns)}"),
    }


async def validate_extraction(s: InvestigationState) -> dict:
    t0 = time.perf_counter()
    a = s["extracted"].address
    detail = f"address_geography={a.geography if a else 'NONE'} zip_conflict={bool(a and a.zip_conflict)}"
    return {"trace": _ev("validate_extraction", t0, detail=detail)}


async def plan_investigation(s: InvestigationState) -> dict:
    t0 = time.perf_counter()
    x = s["extracted"]
    plan = {
        "rent": x.advertised_rent_usd is not None,
        "conversation": bool(x.turns or x.payment_requests or x.landlord_contacted is False),
        "image": x.listing_has_photos is not False
        and bool(s.get("images"))
        or s["providers"].mode == AnalysisMode.FIXTURE,
    }
    return {
        "plan": plan,
        "trace": _ev(
            "plan_investigation",
            t0,
            detail="run=" + ",".join(["property", "landlord"] + [k for k, v in plan.items() if v]),
        ),
    }


def route_checks(s: InvestigationState) -> list[str]:
    nodes = ["check_property"]
    nodes += [f"check_{k}" for k, v in s["plan"].items() if v]
    return nodes


async def _guarded(
    node: str, coro, cls, s: InvestigationState, timeout: float | None = None
) -> tuple[Any, list[TraceEvent]]:
    from app.agents.pipeline import _guard

    t0 = time.perf_counter()
    r = await _guard(coro, cls, timeout or s["engine_timeout_s"])
    # FAILED only for real errors/timeouts; an unconfigured/unavailable source is reported as SKIPPED.
    unavailable = r.availability.value in ("NOT_CONFIGURED", "QUOTA_EXHAUSTED", "UNSUPPORTED_GEOGRAPHY")
    status = "SKIPPED" if unavailable else ("FAILED" if r.error else "COMPLETED")
    return r, _ev(node, t0, status, _check_detail(r))


async def check_property(s: InvestigationState) -> dict:
    r, tr = await _guarded(
        "check_property", property.run(s["extracted"], s["providers"].property_source, s["ctx"]), PropertyResult, s
    )
    return {"property": r, "trace": tr}


async def check_landlord(s: InvestigationState) -> dict:
    r, tr = await _guarded(
        "check_landlord",
        landlord.run(s["extracted"], s["property"], s["ctx"], s["providers"].auth_source),
        LandlordResult,
        s,
    )
    return {"landlord": r, "trace": tr}


async def check_rent(s: InvestigationState) -> dict:
    r, tr = await _guarded("check_rent", rent.run(s["extracted"], s["providers"].rent_source, s["ctx"]), RentResult, s)
    return {"rent": r, "trace": tr}


async def check_conversation(s: InvestigationState) -> dict:
    r, tr = await _guarded(
        "check_conversation",
        conversation.run(s["extracted"], s["providers"].conversation_analyzer, s["ctx"]),
        ConversationResult,
        s,
        # A remote model call can take far longer than a public-data lookup: use the AI stage deadline.
        timeout=_ai_timeout(s) if s["providers"].conversation_analyzer is not None else None,
    )
    tr[0] = tr[0].model_copy(
        update={"detail": tr[0].detail + f" rules={r.rules_status.value} model={r.model_status.value}"}
    )
    return {"conversation": r, "trace": tr}


async def check_image(s: InvestigationState) -> dict:
    r, tr = await _guarded(
        "check_image", image.run(s["extracted"], s["providers"].image_source, s["ctx"], s.get("images")), ImageResult, s
    )
    return {"image": r, "trace": tr}


async def aggregate_node(s: InvestigationState) -> dict:
    t0 = time.perf_counter()
    updates, extra = {}, []
    # Skipped checks: produced by the engines' own missing-input paths (no external I/O) — never PASSED.
    if "rent" not in s:
        updates["rent"] = await rent.run(s["extracted"], s["providers"].rent_source, s["ctx"])
        extra.append("rent")
    if "conversation" not in s:
        updates["conversation"] = await conversation.run(s["extracted"], None, s["ctx"])
        extra.append("conversation")
    if "image" not in s:
        updates["image"] = await image.run(s["extracted"], s["providers"].image_source, s["ctx"], [])
        extra.append("image")
    merged = {**{k: s[k] for k in ("property", "landlord", "rent", "conversation", "image") if k in s}, **updates}
    checks = agg.mark_critical(Checks(**merged))
    contradictions = agg.detect_contradictions(checks)
    comp = agg.completeness(checks)
    detail = (
        f"skipped_filled={','.join(extra) or 'none'} contradictions={len(contradictions)} completeness={comp.score}"
    )
    return {
        **updates,
        "checks": checks,
        "contradictions": contradictions,
        "completeness": comp,
        "trace": _ev("aggregate", t0, detail=detail),
    }


async def assess_risk(s: InvestigationState) -> dict:
    t0 = time.perf_counter()
    verdict, fired = assess(
        RiskInputs(checks=s["checks"], contradictions=s["contradictions"], completeness=s["completeness"])
    )
    return {
        "verdict": verdict,
        "fired": fired,
        "trace": _ev("assess_risk", t0, detail=f"verdict={verdict.value} rules={','.join(f.id for f in fired)}"),
    }


async def retrieve_guidance_node(s: InvestigationState) -> dict:
    t0 = time.perf_counter()
    from app.config import get_settings

    try:
        passages, cits, lims, stats = await asyncio.wait_for(
            retrieve_guidance(s["checks"], getattr(s["providers"], "retriever", None)),
            timeout=get_settings().retrieval_timeout_s,
        )
    except TimeoutError:
        passages, cits, stats = [], [], {"retriever": "timeout", "methods": [], "chunk_refs": [], "latency_ms": None}
        lims = ["Guidance retrieval timed out; official guidance is linked below instead."]
    for c in cits:
        s["ctx"].citations.setdefault(c.id, c)
    detail = (
        f"retriever={stats['retriever']} methods={'+'.join(stats['methods']) or 'none'} "
        f"chunks={','.join(stats['chunk_refs'])[:120]} latency_ms={stats['latency_ms']}"
    )
    return {
        "guidance": passages,
        "guidance_limitations": lims,
        "trace": _ev("retrieve_guidance", t0, "FAILED" if lims and not passages else "COMPLETED", detail),
    }


async def explain_node(s: InvestigationState) -> dict:
    t0 = time.perf_counter()
    template = report_builder.explanation(s["verdict"], s["fired"], s["checks"])
    p = s["providers"]
    try:  # optional stage: a slow/hung model must never cost the user the whole report
        text, source = await asyncio.wait_for(
            explainer.explain(
                s["verdict"],
                s["fired"],
                s["checks"],
                template,
                getattr(p, "text_provider", None),
                mode=getattr(p, "explanation_mode", "template"),
                guidance=s.get("guidance", []),
            ),
            timeout=_ai_timeout(s),
        )
    except TimeoutError:
        text, source = template, "TEMPLATE (model timed out)"
    return {"explanation": text, "explanation_source": source, "trace": _ev("explain", t0, detail=f"source={source}")}


async def finalize(s: InvestigationState) -> dict:
    t0 = time.perf_counter()
    x, ctx, checks = s["extracted"], s["ctx"], s["checks"]
    fixture = ctx.fixture
    trace = list(s.get("trace", [])) + _ev("finalize", t0, detail="report validated")
    report = AnalysisReport(
        report_id=str(uuid.uuid4()),
        created_at=datetime.now(UTC),
        mode=s["providers"].mode,
        demo_scenario=s.get("demo_scenario"),
        demonstration_notice=DEMONSTRATION_NOTICE if fixture else None,
        ruleset_version=RULESET_VERSION,
        verdict=s["verdict"],
        headline=report_builder.HEADLINES[s["verdict"]],
        explanation=s["explanation"],
        explanation_source=s["explanation_source"],
        fired_rules=s["fired"],
        checks=checks,
        contradictions=s["contradictions"],
        completeness=s["completeness"],
        missing_information=s["completeness"].missing_user_inputs,
        questions_for_landlord=report_builder.questions_for_landlord(checks),
        next_actions=report_builder.next_actions(s["verdict"], checks),
        limitations=report_builder.limitations(checks, fixture) + s.get("guidance_limitations", []),
        citations=sorted(ctx.citations.values(), key=lambda c: c.id),
        guidance=s.get("guidance", []),
        execution_trace=trace,
        input_summary=InputSummary(
            address=x.address.raw if x.address else None,
            advertised_rent_usd=x.advertised_rent_usd,
            rental_type=x.rental_type.value,
            bedrooms=x.bedrooms,
            claimed_role=x.claimed_role.value,
            listing_url_host=x.listing_url_host,
            conversation_provided=bool(x.messages_text),
            payment_requests_count=len(x.payment_requests),
        ),
    )
    return {"report": report}


def build_graph():
    g = StateGraph(InvestigationState)
    for name, fn in [
        ("validate_submission", validate_submission),
        ("extract", extract_node),
        ("validate_extraction", validate_extraction),
        ("plan_investigation", plan_investigation),
        ("check_property", check_property),
        ("check_landlord", check_landlord),
        ("check_rent", check_rent),
        ("check_conversation", check_conversation),
        ("check_image", check_image),
        ("assess_risk", assess_risk),
        ("retrieve_guidance", retrieve_guidance_node),
        ("explain", explain_node),
        ("finalize", finalize),
    ]:
        g.add_node(name, fn)
    g.add_node("aggregate", aggregate_node, defer=True)
    g.add_edge(START, "validate_submission")
    g.add_edge("validate_submission", "extract")
    g.add_edge("extract", "validate_extraction")
    g.add_edge("validate_extraction", "plan_investigation")
    g.add_conditional_edges(
        "plan_investigation", route_checks, ["check_property", "check_rent", "check_conversation", "check_image"]
    )
    g.add_edge("check_property", "check_landlord")
    for n in ("check_landlord", "check_rent", "check_conversation", "check_image"):
        g.add_edge(n, "aggregate")
    g.add_edge("aggregate", "assess_risk")
    g.add_edge("assess_risk", "retrieve_guidance")
    g.add_edge("retrieve_guidance", "explain")
    g.add_edge("explain", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


GRAPH = build_graph()
