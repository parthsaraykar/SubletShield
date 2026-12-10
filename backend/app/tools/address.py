"""Deterministic Boston address normalization.

Motivated by a real probe finding (2026-12-10): the FY2026 assessment dataset stores street names as
uppercase body + abbreviated suffix, e.g. "COMMONWEALTH AV", so an exact-match lookup for
"Commonwealth" returned 0 rows (data/manifests/probes/ckan_record__assessment_filter_lookup.json)
while a normalized LIKE query matched. This normalizer produces that canonical form. It is a
best-effort parser, not a geocoder; `parse_complete=False` signals the engines to treat lookups as
less reliable. Phase 2 will cross-check against the city's SAM address dataset.
"""
from __future__ import annotations

import re

from app.schemas.listing import NormalizedAddress

# Assessment-style suffix abbreviations (observed "AV" for Avenue in the FY2026 data).
_SUFFIX = {
    "AVENUE": "AV", "AVE": "AV", "AV": "AV", "STREET": "ST", "ST": "ST", "ROAD": "RD", "RD": "RD",
    "BOULEVARD": "BL", "BLVD": "BL", "PLACE": "PL", "PL": "PL", "TERRACE": "TE", "TER": "TE",
    "COURT": "CT", "CT": "CT", "SQUARE": "SQ", "SQ": "SQ", "PARK": "PK", "PK": "PK",
    "LANE": "LA", "LN": "LA", "DRIVE": "DR", "DR": "DR", "WAY": "WY", "WY": "WY", "HIGHWAY": "HW",
    "CIRCLE": "CI", "CIR": "CI", "ROW": "RO", "WHARF": "WH", "PARKWAY": "PW", "PKWY": "PW",
}
# Note: "#" is not a word character, so it cannot sit behind \b (bug found by test_normalize_address).
_UNIT_RE = re.compile(r"(?:\b(?:APT|APARTMENT|UNIT|STE|SUITE)\b\.?|#)\s*([A-Z0-9-]{1,8})\b")
_ZIP_RE = re.compile(r"\b(0[12]\d{3})(?:-\d{4})?\b")
_CITY_TOKENS = {"BOSTON", "MA", "MASSACHUSETTS", "USA", "US"}
_NEIGHBORHOODS = {"ALLSTON", "BRIGHTON", "DORCHESTER", "ROXBURY", "JAMAICA PLAIN", "SOUTH BOSTON",
                  "EAST BOSTON", "CHARLESTOWN", "MISSION HILL", "FENWAY", "BACK BAY", "ROSLINDALE",
                  "HYDE PARK", "MATTAPAN", "WEST ROXBURY", "SOUTH END", "NORTH END", "BEACON HILL"}


def normalize_address(raw: str, zip_code: str | None = None) -> NormalizedAddress:
    text = raw.upper().strip()
    unit = None
    if m := _UNIT_RE.search(text):
        unit = m.group(1)
        text = text[: m.start()] + text[m.end():]
    zip_found = zip_code
    if m := _ZIP_RE.search(text):
        zip_found = zip_found or m.group(1)
        text = text[: m.start()] + text[m.end():]
    # Keep only the first comma-separated segment (street line); drop city/state segments.
    street_line = re.split(r",", text)[0]
    for n in _NEIGHBORHOODS:
        street_line = re.sub(rf"\b{n}\b", " ", street_line)
    tokens = [t for t in re.split(r"[\s.]+", street_line) if t and t not in _CITY_TOKENS]

    number = None
    if tokens and re.fullmatch(r"\d+[A-Z]?(?:-\d+[A-Z]?)?", tokens[0]):
        number = tokens.pop(0)
    if tokens and tokens[-1] in _SUFFIX:
        tokens[-1] = _SUFFIX[tokens[-1]]
    street = " ".join(tokens) or None

    parts = [p for p in [number, street] if p]
    normalized = " ".join(parts)
    if unit:
        normalized += f" UNIT {unit}"
    if zip_found:
        normalized += f", {zip_found}"
    return NormalizedAddress(
        raw=raw, street_number=number, street_name=street, unit=unit, zip_code=zip_found,
        normalized=normalized or raw.upper(),
        parse_complete=bool(number and street and zip_found),
    )


def same_location(a: NormalizedAddress, b: NormalizedAddress) -> bool:
    """Building-level match (ignores unit). Requires number + street; ZIP must agree when both known."""
    if not (a.street_number and a.street_name and b.street_number and b.street_name):
        return False
    if a.zip_code and b.zip_code and a.zip_code != b.zip_code:
        return False
    return a.street_number == b.street_number and a.street_name == b.street_name
