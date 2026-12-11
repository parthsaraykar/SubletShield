"""Provider interfaces. Business logic (engines, risk) depends only on these protocols, never on a
concrete vendor. Two families:

1. Data sources used by the verification engines (property records, rent benchmarks, image search).
2. AI model providers (vision, text generation, embeddings, tool calling) — contracts defined now,
   real implementations (Cloudflare Workers AI) arrive in Phase 2.

Failure semantics: providers raise the typed exceptions below; engines translate them into UNKNOWN
results with the matching EvidenceAvailability. A provider must never fabricate a "no problems
found" outcome when it could not actually look.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable

from app.schemas.checks import HousingIssue, ImageMatch, PropertyRecord, Provenance, RentBenchmark
from app.schemas.enums import ImageSearchScope, RentalType
from app.schemas.evidence import Citation
from app.schemas.listing import ConversationTurn, NormalizedAddress


class ProviderError(Exception):
    """Base class. `public_message` is safe to show users; internals are never exposed."""

    public_message = "The data source could not be queried."


class SourceNotConfigured(ProviderError):
    public_message = "This data source is not configured in this deployment."


class SourceUnavailable(ProviderError):
    public_message = "The data source is temporarily unavailable or its free quota is exhausted."


class QuotaExhausted(SourceUnavailable):
    public_message = "The free AI allowance for today has been used up, so this step was skipped."


class ProviderRefused(QuotaExhausted):
    """The inference provider refused the request (HTTP 429, e.g. Workers AI 4006 'daily free allocation used up' or a
    rate limit) before running it: nothing was computed, so the reservation settles at zero."""


class SourceFailed(ProviderError):
    public_message = "The data source returned an error."


# ---- Data-source outcomes -------------------------------------------------------------------------

class LookupStatus(StrEnum):
    """Outcome of a successful query. Source failures are exceptions (SourceUnavailable / SourceFailed /
    SourceNotConfigured), never statuses, so a failure can never be mistaken for NOT_FOUND."""

    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"
    AMBIGUOUS = "AMBIGUOUS"  # several plausible records; the provider must NOT pick one
    UNSUPPORTED_GEOGRAPHY = "UNSUPPORTED_GEOGRAPHY"


@dataclass(frozen=True)
class PropertyLookup:
    status: LookupStatus
    record: PropertyRecord | None = None
    housing_issues: list[HousingIssue] = field(default_factory=list)
    source_name: str = ""
    citation: Citation | None = None
    match_level: str = "NONE"  # UNIT | BUILDING | NONE
    candidate_count: int = 0
    provenance: Provenance | None = None


class ImageSearchStatus(StrEnum):
    NO_MATCHES = "NO_MATCHES"
    MATCHES = "MATCHES"


@dataclass(frozen=True)
class ImageSearch:
    status: ImageSearchStatus
    scope: ImageSearchScope
    images_checked: int
    matches: list[ImageMatch] = field(default_factory=list)
    source_name: str = ""
    citation: Citation | None = None


@runtime_checkable
class PropertyRecordsSource(Protocol):
    name: str

    async def lookup(self, address: NormalizedAddress) -> PropertyLookup: ...


@runtime_checkable
class RentBenchmarkSource(Protocol):
    name: str

    async def benchmark(self, zip_code: str, rental_type: RentalType, bedrooms: int | None
                        ) -> tuple[RentBenchmark | None, Citation | None]:
        """Return the most suitable benchmark or (None, None) if no suitable comparable exists."""
        ...


@runtime_checkable
class ImageSearchSource(Protocol):
    """Searches the actual listing photos (bytes). Implementations must report the scope they really used."""

    name: str

    async def search(self, images: list[bytes], listing_address: NormalizedAddress | None) -> ImageSearch: ...


@dataclass(frozen=True)
class AuthorizationVerification:
    verified: bool
    method: str  # human-readable description of what SubletShield itself checked
    source_name: str
    citation: Citation | None = None


@runtime_checkable
class AuthorizationVerificationSource(Protocol):
    """A verification performed BY SubletShield (e.g. a future official licence-registry lookup or an owner
    confirmation workflow using the public mailing address). User statements never come through here."""

    name: str

    async def verify(self, landlord_name: str | None, claimed_role: str,
                     record: PropertyRecord | None) -> AuthorizationVerification: ...


@dataclass(frozen=True)
class ModelFinding:
    code: str
    turn_id: str
    excerpt: str
    severity: str  # LOW / MODERATE / HIGH (recommendation; rules decide)
    context: str
    legitimate_interpretation: str | None = None
    verification_recommendation: str | None = None


@dataclass(frozen=True)
class ContextualAnalysis:
    findings: list[ModelFinding]
    model_id: str
    rejected_findings: int = 0  # findings dropped by validation (e.g. invented quotes)
    usage: ModelUsage | None = None
    complete: bool = True  # False when the model saw only part of the conversation (truncation)


@runtime_checkable
class ContextualConversationAnalyzer(Protocol):
    """Returns structured observations about attributed turns — never a verdict."""

    name: str

    async def analyze(self, turns: list[ConversationTurn]) -> ContextualAnalysis: ...


# ---- AI model provider contracts (Phase 2 implementations) ---------------------------------------

@dataclass(frozen=True)
class ModelUsage:
    model_id: str
    input_tokens: int | None
    output_tokens: int | None
    estimated_neurons: float | None = None


@dataclass(frozen=True)
class TextGeneration:
    text: str
    usage: ModelUsage


@runtime_checkable
class TextGenerationProvider(Protocol):
    model_id: str

    async def generate(self, system: str, user: str, *, max_tokens: int,
                       json_schema: dict | None = None) -> TextGeneration: ...


@runtime_checkable
class VisionProvider(Protocol):
    model_id: str

    async def describe(self, image_bytes: bytes, mime_type: str, instruction: str, *,
                       max_tokens: int) -> TextGeneration: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    model_id: str
    dimensions: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict


@runtime_checkable
class ToolCallingProvider(Protocol):
    model_id: str

    async def choose_tools(self, system: str, user: str, tools: list[dict], *,
                           max_tokens: int) -> list[ToolCall]: ...
