"""User-submitted listing input and the normalized extraction contract."""
from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.enums import (
    AttributionConfidence,
    LandlordRole,
    MessagesSource,
    PaymentMethod,
    PaymentPurpose,
    RentalType,
    SpeakerRole,
)
from app.security.url_safety import UnsafeURLError, validate_listing_url

_STRICT = ConfigDict(extra="forbid", str_strip_whitespace=True, json_schema_serialization_defaults_required=True)


class PaymentRequest(BaseModel):
    model_config = _STRICT

    method: PaymentMethod = PaymentMethod.UNKNOWN
    purpose: PaymentPurpose = PaymentPurpose.OTHER
    amount_usd: float | None = Field(default=None, ge=0, le=100_000)
    requested_before_viewing: bool | None = Field(
        default=None, description="True if payment was requested before an in-person/verified viewing.")


class VerificationSteps(BaseModel):
    """Things the user states they have done. These are user attestations, not verified facts."""

    model_config = _STRICT

    toured_in_person: bool | None = None
    owner_confirmed_independently: bool | None = Field(
        default=None,
        description=("True if the user contacted the owner or management company using contact details "
                     "obtained independently of the listing (e.g. public records), and they confirmed it."))


class ListingInput(BaseModel):
    """Any useful combination of listing information. Every field is optional, but at least one
    substantive field must be present. Images are not accepted in Phase 1 (contract in
    app/security/uploads.py; multipart endpoint deferred)."""

    model_config = _STRICT

    listing_url: str | None = Field(default=None, max_length=2048)
    address: str | None = Field(default=None, max_length=200)
    zip_code: str | None = Field(default=None, pattern=r"^\d{5}$")
    advertised_rent_usd: float | None = Field(default=None, gt=0, le=100_000,
                                              description="Advertised monthly rent in USD.")
    rental_type: RentalType = RentalType.UNSPECIFIED
    bedrooms: int | None = Field(default=None, ge=0, le=10, description="0 = studio. For rooms, unit size.")
    lease_duration_months: int | None = Field(default=None, ge=1, le=60)
    landlord_name: str | None = Field(default=None, max_length=120)
    claimed_role: LandlordRole = LandlordRole.UNKNOWN
    messages_text: str | None = Field(default=None, max_length=20_000,
                                      description="Pasted conversation. Treated as untrusted data. Lines may be "
                                                  "labelled 'Landlord:' / 'Me:' to attribute speakers.")
    messages_source: MessagesSource = Field(
        default=MessagesSource.UNKNOWN,
        description="LANDLORD_ONLY if every pasted line was written by the landlord; FULL_CONVERSATION if both "
                    "sides are included (unlabelled lines are then of unknown speaker).")
    utilities_included: bool | None = Field(default=None, description="Whether advertised rent includes utilities.")
    deposit_usd: float | None = Field(default=None, ge=0, le=100_000)
    payment_requests: list[PaymentRequest] = Field(default_factory=list, max_length=10)
    listing_has_photos: bool | None = Field(
        default=None, description="False means the listing explicitly has no photos (image check N/A).")
    landlord_contacted: bool | None = Field(
        default=None, description="False means no contact yet (conversation check N/A).")
    verification_steps: VerificationSteps = Field(default_factory=VerificationSteps)
    consent_external_ai: bool = Field(
        default=False,
        description="Explicit per-request consent to send (redacted) conversation text and report context to the "
                    "external AI provider (Cloudflare Workers AI). Default false: no private content is sent.")

    @field_validator("listing_url")
    @classmethod
    def _safe_url(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        try:
            return validate_listing_url(v)
        except UnsafeURLError as e:
            raise ValueError(str(e)) from e

    @field_validator("address", "landlord_name", "messages_text")
    @classmethod
    def _empty_to_none(cls, v: str | None) -> str | None:
        return v or None

    def has_substantive_content(self) -> bool:
        return any([self.listing_url, self.address, self.advertised_rent_usd, self.landlord_name,
                    self.messages_text, self.payment_requests])


class ExtractionMethod(StrEnum):
    STRUCTURED_INPUT = "STRUCTURED_INPUT"  # fields typed by the user (Phase 1)
    VISION_MODEL = "VISION_MODEL"  # Phase 2+: screenshot extraction
    TEXT_MODEL = "TEXT_MODEL"  # Phase 2+: free-text extraction


class NormalizedAddress(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    raw: str
    street_number: str | None = None
    street_name: str | None = None  # uppercase body, Boston-assessment style suffix ("COMMONWEALTH AV")
    unit: str | None = None
    zip_code: str | None = None
    municipality: str | None = None
    neighborhood: str | None = None
    state: str | None = None
    zip_conflict: bool = False
    geography: Literal["BOSTON", "OUTSIDE_BOSTON", "AMBIGUOUS", "UNKNOWN"] = "UNKNOWN"
    normalized: str
    parse_complete: bool
    notes: list[str] = Field(default_factory=list)


class ConversationTurn(BaseModel):
    """One message of a conversation with explicit, uncertainty-aware speaker attribution."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str = Field(pattern=r"^[a-z0-9_:-]{1,40}$")
    speaker: SpeakerRole
    content: str = Field(max_length=20_000)
    source_ref: str = Field(max_length=80, description="e.g. 'messages_text:line:3' or 'screenshot:2'")
    attribution_confidence: AttributionConfidence
    attribution_basis: str = Field(max_length=200)


class ExtractedListing(BaseModel):
    """Normalized facts the engines consume. Produced by the extraction stage."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    extraction_method: ExtractionMethod
    address: NormalizedAddress | None
    advertised_rent_usd: float | None
    rental_type: RentalType
    bedrooms: int | None
    lease_duration_months: int | None
    landlord_name: str | None
    claimed_role: LandlordRole
    messages_text: str | None
    messages_source: MessagesSource = MessagesSource.UNKNOWN
    turns: list[ConversationTurn] = Field(default_factory=list)
    utilities_included: bool | None = None
    deposit_usd: float | None = None
    payment_requests: list[PaymentRequest]
    listing_has_photos: bool | None
    landlord_contacted: bool | None
    verification_steps: VerificationSteps
    listing_url_host: str | None = None
