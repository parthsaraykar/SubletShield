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

from app.schemas.checks import HousingIssue, ImageMatch, PropertyRecord, RentBenchmark
from app.schemas.enums import ImageSearchScope, RentalType
from app.schemas.evidence import Citation
from app.schemas.listing import NormalizedAddress


class ProviderError(Exception):
    """Base class. `public_message` is safe to show users; internals are never exposed."""

    public_message = "The data source could not be queried."


class SourceNotConfigured(ProviderError):
    public_message = "This data source is not configured in this deployment."


class SourceUnavailable(ProviderError):
    public_message = "The data source is temporarily unavailable or its free quota is exhausted."


class SourceFailed(ProviderError):
    public_message = "The data source returned an error."


# ---- Data-source outcomes -------------------------------------------------------------------------

class LookupStatus(StrEnum):
    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"


@dataclass(frozen=True)
class PropertyLookup:
    status: LookupStatus
    record: PropertyRecord | None = None
    housing_issues: list[HousingIssue] = field(default_factory=list)
    source_name: str = ""
    citation: Citation | None = None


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
    name: str

    async def search(self, listing_address: NormalizedAddress | None) -> ImageSearch: ...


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
