"""Enumerations shared by the backend and (via OpenAPI) the frontend.

Values are stable string constants: they appear in API responses, database CHECK constraints and
the evaluation harness. Changing a value is a breaking contract change.
"""
from enum import StrEnum


class CheckStatus(StrEnum):
    """Outcome of one verification check.

    UNKNOWN and NOT_APPLICABLE are deliberately distinct:
      * UNKNOWN        – the check applies, but could not be determined (missing input, source
                         unavailable, provider not configured, error, insufficient evidence).
      * NOT_APPLICABLE – the check does not apply to this listing, by an explicit user statement
                         (e.g. "the listing has no photos"). Missing input is never NOT_APPLICABLE.
    """

    PASSED = "PASSED"
    WARNING = "WARNING"
    HIGH_RISK = "HIGH_RISK"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


DETERMINATE_STATUSES = frozenset({CheckStatus.PASSED, CheckStatus.WARNING, CheckStatus.HIGH_RISK})


class RiskVerdict(StrEnum):
    CHECKS_PASSED = "CHECKS_PASSED"  # no indicators found by the checks that ran; NOT a guarantee
    CAUTION = "CAUTION"  # warning signs or insufficient evidence
    LIKELY_SCAM = "LIKELY_SCAM"  # strong scam indicators; a risk assessment, not an accusation


class AnalysisMode(StrEnum):
    FIXTURE = "FIXTURE"  # explicitly selected demonstration scenario; no real verification
    LIVE = "LIVE"  # user-supplied listing analysed with configured real providers only


class CheckName(StrEnum):
    PROPERTY = "PROPERTY"
    LANDLORD = "LANDLORD"
    RENT = "RENT"
    IMAGE = "IMAGE"
    CONVERSATION = "CONVERSATION"


class ClaimType(StrEnum):
    """The specific claim an evidence item bears on. A check may only be PASSED by direct
    supporting evidence for that check's own primary claim."""

    PROPERTY_EXISTS = "PROPERTY_EXISTS"
    PROPERTY_USE_CONSISTENT = "PROPERTY_USE_CONSISTENT"
    HOUSING_CONDITION_RECORD = "HOUSING_CONDITION_RECORD"  # reported separately, never a fraud signal
    ROLE_CONSISTENT_WITH_RECORDS = "ROLE_CONSISTENT_WITH_RECORDS"
    AUTHORIZATION_INDEPENDENTLY_CONFIRMED = "AUTHORIZATION_INDEPENDENTLY_CONFIRMED"
    RENT_NOT_ANOMALOUSLY_LOW = "RENT_NOT_ANOMALOUSLY_LOW"
    IMAGES_NOT_REUSED_ELSEWHERE = "IMAGES_NOT_REUSED_ELSEWHERE"
    # Phase 2 semantics: "no warning signs were detected by BOTH the deterministic rules and a completed contextual
    # model analysis". It never means the conversation is proven safe.
    CONVERSATION_NO_WARNING_SIGNS_DETECTED = "CONVERSATION_NO_WARNING_SIGNS_DETECTED"
    USER_REPORTED_VERIFICATION = "USER_REPORTED_VERIFICATION"
    PAYMENT_REQUEST_SAFE = "PAYMENT_REQUEST_SAFE"


class EvidenceStance(StrEnum):
    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"
    NEUTRAL = "NEUTRAL"  # informational (e.g. housing violation records)


class EvidenceRelevance(StrEnum):
    DIRECT = "DIRECT"  # bears directly on the claim (e.g. assessment record for this parcel)
    INDIRECT = "INDIRECT"  # related but not specific (e.g. ZIP-level all-unit rent index)
    CONTEXTUAL = "CONTEXTUAL"  # background guidance, not about this listing


class EvidenceQuality(StrEnum):
    OFFICIAL_RECORD = "OFFICIAL_RECORD"  # government public record
    PUBLISHED_BENCHMARK = "PUBLISHED_BENCHMARK"  # e.g. HUD SAFMR, Zillow ZORI
    AUTHORITATIVE_GUIDANCE = "AUTHORITATIVE_GUIDANCE"  # e.g. FTC consumer guidance
    DETERMINISTIC_RULE = "DETERMINISTIC_RULE"  # output of a transparent rule over user input
    SEARCH_SERVICE = "SEARCH_SERVICE"  # result of an image/web search service
    USER_ATTESTATION = "USER_ATTESTATION"  # something the user states they did/observed — never verified by us
    INDEPENDENT_VERIFICATION = "INDEPENDENT_VERIFICATION"  # verification performed by a SubletShield-run source
    MODEL_INFERENCE = "MODEL_INFERENCE"  # LLM/vision output (Phase 2+)


class EvidenceAvailability(StrEnum):
    """Why a check does or does not have evidence. Independent of status."""

    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    MISSING_USER_INPUT = "MISSING_USER_INPUT"
    SOURCE_NO_MATCH = "SOURCE_NO_MATCH"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    SOURCE_ERROR = "SOURCE_ERROR"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    NO_SUITABLE_BENCHMARK = "NO_SUITABLE_BENCHMARK"
    DECLARED_NOT_APPLICABLE = "DECLARED_NOT_APPLICABLE"
    UNSUPPORTED_GEOGRAPHY = "UNSUPPORTED_GEOGRAPHY"
    AMBIGUOUS_MATCH = "AMBIGUOUS_MATCH"
    INSUFFICIENT_CONTENT = "INSUFFICIENT_CONTENT"
    UNCERTAIN_INTERPRETATION = "UNCERTAIN_INTERPRETATION"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    CONSENT_NOT_GIVEN = "CONSENT_NOT_GIVEN"


class Severity(StrEnum):
    """Magnitude of a risk indicator. Not a probability."""

    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"


class RentalType(StrEnum):
    ENTIRE_UNIT = "ENTIRE_UNIT"
    PRIVATE_ROOM = "PRIVATE_ROOM"
    SHARED_ROOM = "SHARED_ROOM"
    SHORT_TERM_SUBLET = "SHORT_TERM_SUBLET"
    UNSPECIFIED = "UNSPECIFIED"


class LandlordRole(StrEnum):
    OWNER = "OWNER"
    BROKER = "BROKER"
    PROPERTY_MANAGER = "PROPERTY_MANAGER"
    TENANT = "TENANT"  # current tenant re-letting / finding a roommate
    SUBLETTER = "SUBLETTER"
    UNKNOWN = "UNKNOWN"


class NameMatch(StrEnum):
    MATCH = "MATCH"
    PARTIAL = "PARTIAL"
    MISMATCH = "MISMATCH"
    NOT_COMPARABLE = "NOT_COMPARABLE"  # e.g. record owner is an LLC/trust, or role is tenant/subletter
    UNKNOWN = "UNKNOWN"


class PaymentMethod(StrEnum):
    CASH = "CASH"
    CHECK = "CHECK"
    MONEY_ORDER = "MONEY_ORDER"
    WIRE_TRANSFER = "WIRE_TRANSFER"
    ZELLE = "ZELLE"
    VENMO = "VENMO"
    CASH_APP = "CASH_APP"
    PAYPAL = "PAYPAL"
    GIFT_CARD = "GIFT_CARD"
    CRYPTOCURRENCY = "CRYPTOCURRENCY"
    RENTAL_PLATFORM = "RENTAL_PLATFORM"  # payment through an established rental platform/portal
    OTHER = "OTHER"
    UNKNOWN = "UNKNOWN"


IRREVERSIBLE_PAYMENT_METHODS = frozenset({
    PaymentMethod.WIRE_TRANSFER, PaymentMethod.ZELLE, PaymentMethod.CASH_APP, PaymentMethod.VENMO,
    PaymentMethod.GIFT_CARD, PaymentMethod.CRYPTOCURRENCY, PaymentMethod.CASH, PaymentMethod.MONEY_ORDER,
})


class PaymentPurpose(StrEnum):
    APPLICATION_FEE = "APPLICATION_FEE"
    HOLDING_FEE = "HOLDING_FEE"
    SECURITY_DEPOSIT = "SECURITY_DEPOSIT"
    FIRST_MONTH = "FIRST_MONTH"
    OTHER = "OTHER"


class ImageSearchScope(StrEnum):
    NONE = "NONE"
    LOCAL_DUPLICATE = "LOCAL_DUPLICATE"  # perceptual-hash comparison against our own corpus only
    INTERNET_REVERSE_SEARCH = "INTERNET_REVERSE_SEARCH"


class SpeakerRole(StrEnum):
    LANDLORD = "LANDLORD"  # landlord, owner, broker, manager or subletter offering the unit
    STUDENT = "STUDENT"  # the user / prospective renter
    THIRD_PARTY = "THIRD_PARTY"
    UNKNOWN = "UNKNOWN"


class AttributionConfidence(StrEnum):
    HIGH = "HIGH"  # explicit role label ("Landlord:", "Me:")
    MEDIUM = "MEDIUM"  # landlord's name as label, or user declared all text is from the landlord
    LOW = "LOW"  # unlabelled or unrecognised label


class MessagesSource(StrEnum):
    LANDLORD_ONLY = "LANDLORD_ONLY"  # the user states every pasted line was written by the landlord
    FULL_CONVERSATION = "FULL_CONVERSATION"  # both sides; unlabelled lines are of unknown speaker
    UNKNOWN = "UNKNOWN"


class AnalysisStepStatus(StrEnum):
    COMPLETED = "COMPLETED"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    FAILED = "FAILED"
    NOT_REQUESTED = "NOT_REQUESTED"
    SKIPPED = "SKIPPED"
