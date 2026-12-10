"""Live (real) data-source providers.

Phase 1 status: NOT IMPLEMENTED. Each live source fails closed by raising SourceNotConfigured, which
the engines turn into UNKNOWN results. A LIVE analysis can therefore never reach CHECKS_PASSED until
real, tested integrations exist. Planned Phase 2 implementations (feasibility verified 2026-12-10, see
docs/DATA_SOURCE_FEASIBILITY.md):
  * property: Boston CKAN datastore_search_sql on the FY2026 assessment resource + RentSmart / violations
  * rent: HUD FY2027 SAFMR xlsx snapshot (credential-free download) loaded into rent_benchmarks
  * image: Google Cloud Vision Web Detection only if the owner approves a billing account; else UNKNOWN
"""
from __future__ import annotations

from app.providers.base import (
    AuthorizationVerification,
    ContextualAnalysis,
    ImageSearch,
    PropertyLookup,
    SourceNotConfigured,
)
from app.schemas.checks import RentBenchmark
from app.schemas.enums import RentalType
from app.schemas.evidence import Citation
from app.schemas.listing import NormalizedAddress


class UnconfiguredPropertySource:
    name = "live:property-records (not configured)"

    async def lookup(self, address: NormalizedAddress) -> PropertyLookup:
        raise SourceNotConfigured()


class UnconfiguredRentSource:
    name = "live:rent-benchmarks (not configured)"

    async def benchmark(self, zip_code: str, rental_type: RentalType, bedrooms: int | None
                        ) -> tuple[RentBenchmark | None, Citation | None]:
        raise SourceNotConfigured()


class UnconfiguredImageSource:
    name = "live:image-search (not configured)"

    async def search(self, images: list[bytes], listing_address: NormalizedAddress | None) -> ImageSearch:
        raise SourceNotConfigured()


class UnconfiguredAuthorizationSource:
    """No SubletShield-run authorization verification exists yet (licence-registry automation is blocked by
    mass.gov; an owner-confirmation workflow is future work). Landlord checks therefore stay UNKNOWN in LIVE."""

    name = "live:authorization-verification (not available)"

    async def verify(self, landlord_name, claimed_role, record) -> AuthorizationVerification:
        raise SourceNotConfigured()


class UnconfiguredConversationAnalyzer:
    name = "live:contextual-analysis (not configured)"

    async def analyze(self, turns) -> ContextualAnalysis:
        raise SourceNotConfigured()
