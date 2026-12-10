"""User-submitted listing input and the normalized extraction contract."""
from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.enums import LandlordRole, PaymentMethod, PaymentPurpose, RentalType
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
                                      description="Pasted landlord conversation. Treated as untrusted data.")
    payment_requests: list[PaymentRequest] = Field(default_factory=list, max_length=10)
    listing_has_photos: bool | None = Field(
        default=None, description="False means the listing explicitly has no photos (image check N/A).")
    landlord_contacted: bool | None = Field(
        default=None, description="False means no contact yet (conversation check N/A).")
    verification_steps: VerificationSteps = Field(default_factory=VerificationSteps)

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
    normalized: str
    parse_complete: bool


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
    payment_requests: list[PaymentRequest]
    listing_has_photos: bool | None
    landlord_contacted: bool | None
    verification_steps: VerificationSteps
    listing_url_host: str | None = None
