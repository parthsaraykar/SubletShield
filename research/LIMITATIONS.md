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
