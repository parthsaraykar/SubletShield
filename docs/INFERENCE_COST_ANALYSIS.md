# Inference Cost and Quota Analysis

All numbers are **estimates** derived from published rates (pricing page, 2026-12-10); nothing below was measured.

Rates (neurons per million tokens): gpt-oss-20b 18,182 in / 27,273 out; llama-3.2-11b-vision 4,410 in / 61,493 out;
bge-small 1,841 in. Free allocation: 10,000 neurons/day; "All limits reset daily at 00:00 UTC"; on the free plan
operations beyond the limit fail (no charge).

## Per-analysis reservations used by the code (`app/quota.py`, `app/providers/cloudflare.py`)
| Call | Reservation formula | Example |
|---|---|---|
| Contextual analysis | ceil(chars/4) in + max_tokens(700) out | 3,000-char prompt → 750 in, 700 out → 13.6 + 19.1 ≈ **32.7 neurons** |
| Repair attempt (if needed) | same again | +≈ 33 |
| Explanation | prompt tokens + 500 out | ~2,000 in → 36.4 + 13.6 ≈ **50 neurons** |
| Screenshot read (per image) | (prompt + 1,600 assumed image tokens) in + 700 out | ≈ 2,100 in → 9.3 + 43.0 ≈ **52 neurons/image** |
| Query embedding | tokens × 1,841/1e6 | negligible (< 0.1) |
Typical text-only analysis ≈ 83 neurons (≈ 115 with a repair); with 2 screenshots ≈ 190 neurons.
Configured caps: daily 8,000 neurons (20% margin below the free tier), per analysis 1,500, concurrency 2, images 4.
At ≈ 100–190 neurons, the daily cap supports roughly **40–95 AI-assisted analyses/day** (estimate). Deterministic
checks continue without limit when AI quota is exhausted.

## Accounting caveats
* The image token cost of llama-3.2-11b-vision is undocumented; the 1,600-token reservation is an assumption, and
  vision calls settle at the full reservation unless usage is reported.
* `usage` fields are undocumented; when absent, tokens are estimated as chars/4 and labelled `estimated_chars_div_4`.
* After a failed request with unknown usage, the full reservation is kept (no refund) to avoid under-counting.
* The quota store's day boundary is UTC (migration 0002), matching Cloudflare's documented reset.
* Strict mode (default) refuses model calls if the quota database is unavailable.
