# Recorded Analyze Boston responses (replay fixtures, NOT live data)

- **Source:** City of Boston, Analyze Boston CKAN `datastore_search`. Public, PDDL licence.
- **Resources:** Property Assessment `ee73430d-96c0-423e-ad21-c4cfb54c8961`, SAM addresses, Building and Property Violations, RentSmart.
- **Recorded:** 2026-12-11 by `backend/record_boston_fixtures.py`. Each file keeps the request URL, the parameters and the HTTP status.
- **Sanitized (2026-12-11):** `OWNER` values were replaced with placeholders.
  - Individuals become `REDACTED INDIVIDUAL`.
  - Private entities become `REDACTED ENTITY (<type>)`.
  - Only public bodies are kept.
  - Every other field is the raw public record.
  - Re-apply with `uv run python record_boston_fixtures.py --resanitize`.
- **Use:** offline replay tests only (`backend/tests/integration/test_boston_recorded.py`). The product queries the live API at request time; these files are never served as live evidence.
