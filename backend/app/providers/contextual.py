"""Contextual conversation analyzer backed by a TextGenerationProvider (Cloudflare gpt-oss-20b in production).

Safeguards: prompt versioned in prompts/conversation_analysis_v1.md (hash recorded); turns are PII-redacted before
leaving the backend; turns are passed as JSON data with an explicit untrusted-data instruction; output must parse
into a strict schema (one bounded repair attempt); findings must reference an existing non-student turn and quote
an exact excerpt of it, otherwise they are rejected and counted. The model never returns a verdict.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.providers.base import ContextualAnalysis, ModelFinding, SourceFailed, TextGenerationProvider
from app.schemas.enums import SpeakerRole
from app.schemas.listing import ConversationTurn
from app.security.redaction import redact

PROMPT_PATH = Path(__file__).resolve().parents[3] / "prompts" / "conversation_analysis_v1.md"
PROMPT_VERSION = "conversation_analysis_v1"
CODES = Literal["GIFT_CARD_PAYMENT", "CRYPTO_PAYMENT", "IRREVERSIBLE_PAYMENT_METHOD", "BANK_TRANSFER",
                "PAYMENT_BEFORE_VIEWING", "KEYS_BY_MAIL", "NO_TOUR_OR_OWNER_AWAY", "SENSITIVE_INFO_EARLY", "NO_LEASE",
                "URGENCY_PRESSURE", "IDENTITY_EVASION", "CONTRADICTORY_CLAIMS", "CONTEXTUAL_WARNING_SIGN"]


class _Finding(BaseModel):
    model_config = ConfigDict(extra="ignore")
    code: CODES
    turn_id: str = Field(max_length=40)
    excerpt: str = Field(min_length=4, max_length=240)
    severity: Literal["LOW", "MODERATE", "HIGH"]
    context: Literal["ASSERTED", "NEGATED", "CAUTIONARY", "QUESTION", "HYPOTHETICAL"] = "ASSERTED"
    legitimate_interpretation: str | None = Field(default=None, max_length=300)
    verification_recommendation: str | None = Field(default=None, max_length=300)


class _Output(BaseModel):
    model_config = ConfigDict(extra="ignore")
    findings: list[_Finding] = Field(max_length=20)


OUTPUT_SCHEMA = {"name": "conversation_findings", "schema": _Output.model_json_schema()}


def prompt_text() -> tuple[str, str]:
    text = PROMPT_PATH.read_text()
    return text, hashlib.sha256(text.encode()).hexdigest()[:12]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _parse(text: str) -> _Output:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    return _Output.model_validate(json.loads(t))


class ModelContextualAnalyzer:
    name = "model:contextual-analysis"

    def __init__(self, provider: TextGenerationProvider, max_tokens: int = 700):
        self.provider, self.max_tokens = provider, max_tokens

    async def analyze(self, turns: list[ConversationTurn]) -> ContextualAnalysis:
        system, _ = prompt_text()
        red = {t.id: redact(t.content).text for t in turns}
        payload = [{"id": t.id, "speaker": t.speaker.value, "content": red[t.id][:2000]} for t in turns[:60]]
        complete = len(turns) <= 60 and all(len(red[t.id]) <= 2000 for t in turns)
        user = "<turns>\n" + json.dumps(payload, ensure_ascii=False) + "\n</turns>"
        gen = await self.provider.generate(system, user, max_tokens=self.max_tokens, json_schema=OUTPUT_SCHEMA)
        try:
            out = _parse(gen.text)
        except (ValueError, ValidationError):
            gen = await self.provider.generate(system, user + "\nReturn ONLY valid JSON of the form "
                                               '{"findings": [...]}.', max_tokens=self.max_tokens,
                                               json_schema=OUTPUT_SCHEMA)
            try:
                out = _parse(gen.text)
            except (ValueError, ValidationError) as e:
                raise SourceFailed("model output did not match the schema") from e
        by_id = {t.id: t for t in turns}
        kept, rejected = [], 0
        for f in out.findings:
            t = by_id.get(f.turn_id)
            if t is None or t.speaker == SpeakerRole.STUDENT or _norm(f.excerpt) not in _norm(red[t.id]):
                rejected += 1
                continue
            kept.append(ModelFinding(**f.model_dump()))
        return ContextualAnalysis(findings=kept, model_id=self.provider.model_id, rejected_findings=rejected,
                                  usage=gen.usage, complete=complete)
