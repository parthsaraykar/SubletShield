# Limitations (living)

## Phase 1 system
- All record, benchmark and image results in demos are fictional fixtures; no real-world verification occurs yet.
- LIVE mode runs only the deterministic conversation baseline; other checks return UNKNOWN.
- Conversation rules: English only, no speaker attribution, pattern coverage limited to known scam behaviours.
- Thresholds (rent ratios 0.50/0.75, completeness 0.6) are uncalibrated design choices.
- Name matching is a heuristic and cannot verify identity; licence checks are manual.
- Rate limiting is in-memory and per-IP (single instance).
- Database security is verified only against a local shim, not hosted Supabase.
- No accessibility audit beyond basic semantics; tested only in Chromium (desktop + Pixel 7 emulation).

## Data
- Public records can be outdated; owners may be LLCs/trusts; SAFMR is a program standard, not market asking rent;
  ZORI is an all-unit index. Free-tier limits and terms can change.

## Research
- No dataset or experiments yet; planned synthetic data may not reflect real scam distributions.

## Phase 2 additions
- **No real AI yet:** no real model inference has run, because there are no Cloudflare credentials. Every AI
  component is validated only against mocks.
- **Landlord authorization:** it is never verified in live mode, because no SubletShield-run verification source
  exists. Live CHECKS_PASSED is therefore effectively unreachable, which is a deliberate safety trade-off.
- **Rent benchmarks:** HUD SAFMR data is not loaded, because automated download is blocked by a WAF challenge, so
  live rent checks are UNKNOWN. Zillow terms are unverified.
- **RAG:** retrieval is keyword-only until embeddings exist. City of Boston text is cached locally and not
  redistributed.
- **Address parsing:** heuristic. Only City of Boston is supported; other towns are UNSUPPORTED_GEOGRAPHY.
- **Dev evaluation:** the dev conversation set is synthetic and was written by the rule designer, so its numbers
  are circular.
