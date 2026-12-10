"""Multimodal extraction from screenshots (vision model) into a REVIEWABLE draft.

The draft is never submitted automatically: the user confirms or corrects every field before an investigation.
Every field carries source attribution (which image, which visible text). Values whose source text does not
support them are dropped; nothing is invented for missing fields. Chat speaker roles read from screenshots are LOW
confidence until the user confirms them.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.providers.base import QuotaExhausted, SourceNotConfigured, VisionProvider
from app.schemas.enums import AnalysisStepStatus, AttributionConfidence, SpeakerRole
from app.schemas.listing import ConversationTurn
from app.security.uploads import SanitizedImage

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "screenshot_extraction_v1.md"
ImageKind = Literal["listing_screenshot", "chat_screenshot", "photo"]
FIELD_NAMES = ("address", "unit", "rent_usd_per_month", "bedrooms", "rental_type", "deposit_usd", "lease_months",
               "landlord_name", "landlord_role", "payment_methods")
_ENUMS = {"rental_type": {"ENTIRE_UNIT", "PRIVATE_ROOM", "SHARED_ROOM", "SHORT_TERM_SUBLET"},
          "landlord_role": {"OWNER", "BROKER", "PROPERTY_MANAGER", "TENANT", "SUBLETTER"}}
_NUMERIC = {"rent_usd_per_month": (1, 100_000), "bedrooms": (0, 10), "deposit_usd": (0, 100_000),
            "lease_months": (1, 60)}


class ExtractedField(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)
    name: str
    value: str | float | list[str]
    source_ref: str  # e.g. "listing_screenshot:1"
    source_text: str = Field(max_length=300)
    status: Literal["MODEL_EXTRACTED_UNCONFIRMED"] = "MODEL_EXTRACTED_UNCONFIRMED"


class ExtractionDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)
    status: AnalysisStepStatus
    model_id: str | None = None
    images_received: int
    images_processed: int
    rejected_images: list[str] = Field(default_factory=list)
    fields: list[ExtractedField] = Field(default_factory=list)
    dropped_fields: int = 0
    conversation_turns: list[ConversationTurn] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _supported(name: str, value, source_text: str) -> bool:
    src = _norm(source_text)
    if not src:
        return False
    if name in _NUMERIC:
        digits = re.sub(r"\D", "", str(int(value)) if isinstance(value, float) and value.is_integer() else str(value))
        return bool(digits) and digits in re.sub(r"\D", "", source_text)
    if name in _ENUMS:
        return True  # categorical interpretation of visible text; user must confirm
    if isinstance(value, list):
        return all(_norm(v) and _norm(v) in src for v in value)
    return _norm(value) in src


def parse_model_output(text: str, source_ref: str, kind: ImageKind) -> tuple[list[ExtractedField],
                                                                             list[ConversationTurn], int]:
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    data = json.loads(t)
    if not isinstance(data, dict):
        raise ValueError("not an object")
    fields, dropped = [], 0
    for name, item in (data.get("fields") or {}).items():
        if name not in FIELD_NAMES or item is None:
            continue
        if not isinstance(item, dict) or "value" not in item or not isinstance(item.get("source_text"), str):
            dropped += 1
            continue
        v = item["value"]
        if name in _NUMERIC:
            try:
                v = float(v)
            except (TypeError, ValueError):
                dropped += 1
                continue
            lo, hi = _NUMERIC[name]
            if not lo <= v <= hi:
                dropped += 1
                continue
        elif name in _ENUMS and v not in _ENUMS[name]:
            dropped += 1
            continue
        elif name == "payment_methods":
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                dropped += 1
                continue
        elif not isinstance(v, str) or not v.strip():
            dropped += 1
            continue
        if not _supported(name, v, item["source_text"]):
            dropped += 1  # value not supported by the text the model says it read
            continue
        try:
            fields.append(ExtractedField(name=name, value=v, source_ref=source_ref, source_text=item["source_text"]))
        except ValidationError:
            dropped += 1
    turns: list[ConversationTurn] = []
    if kind == "chat_screenshot":
        for i, m in enumerate(data.get("chat_turns") or [], start=1):
            if not isinstance(m, dict) or not isinstance(m.get("text"), str) or not m["text"].strip():
                continue
            spk = m.get("speaker") if m.get("speaker") in ("LANDLORD", "STUDENT", "UNKNOWN") else "UNKNOWN"
            turns.append(ConversationTurn(
                id=f"{source_ref.replace(':', '_')}_t{i}"[:40], speaker=SpeakerRole(spk), content=m["text"][:5000],
                source_ref=source_ref, attribution_confidence=AttributionConfidence.LOW,
                attribution_basis="vision model reading of chat layout (unconfirmed)"))
    return fields, turns, dropped


async def extract_from_images(images: list[tuple[ImageKind, SanitizedImage]], vision: VisionProvider | None,
                              consent: bool, rejected: list[str]) -> ExtractionDraft:
    base = dict(images_received=len(images) + len(rejected), rejected_images=rejected)
    lim = ["Extracted values are unconfirmed model readings. Please check and correct them before continuing.",
           "Screenshots are processed in memory and are not stored."]
    if not consent:
        return ExtractionDraft(status=AnalysisStepStatus.NOT_REQUESTED, images_processed=0, limitations=lim + [
            "You did not consent to external AI processing, so nothing was sent to a model. Enter details manually."],
            **base)
    if vision is None:
        return ExtractionDraft(status=AnalysisStepStatus.NOT_CONFIGURED, images_processed=0, limitations=lim + [
            "Screenshot reading is not available in this deployment. Enter details manually."], **base)
    instruction = PROMPT.read_text()
    fields: list[ExtractedField] = []
    turns: list[ConversationTurn] = []
    dropped, processed = 0, 0
    status = AnalysisStepStatus.COMPLETED
    counters: dict[str, int] = {}
    for kind, img in images:
        if kind == "photo":
            continue  # photos are not read for text; photo reuse search is not available
        counters[kind] = counters.get(kind, 0) + 1
        ref = f"{kind}:{counters[kind]}"
        try:
            gen = await vision.describe(img.data, img.mime_type, instruction, max_tokens=700)
            f, t, d = parse_model_output(gen.text, ref, kind)
            fields += f
            turns += t
            dropped += d
            processed += 1
        except SourceNotConfigured:
            status = AnalysisStepStatus.NOT_CONFIGURED
            break
        except QuotaExhausted:
            status = AnalysisStepStatus.QUOTA_EXHAUSTED
            break
        except (ValueError, ValidationError):
            dropped += 1
            lim.append(f"The reading of {ref} could not be interpreted and was skipped.")
        except Exception:  # noqa: BLE001
            status = AnalysisStepStatus.FAILED
            break
    if any(k == "photo" for k, _ in images):
        lim.append("Photos were checked for safety but not searched: photo reuse search is not available yet.")
    return ExtractionDraft(status=status, model_id=getattr(vision, "model_id", None), images_processed=processed,
                           fields=fields, dropped_fields=dropped, conversation_turns=turns, limitations=lim, **base)
