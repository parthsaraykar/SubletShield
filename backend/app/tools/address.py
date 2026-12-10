"""Deterministic address parsing and Boston geography classification (v2).

v1 stripped neighborhood/city names anywhere in the street line, turning "25 Boston Street" into "25 ST" and
"12 Beacon Hill Avenue" into "12 AV" (external review, Phase 1). v2 parses components separately:

    [number] [street name ... suffix] [unit] , [municipality / neighborhood] , [state] [ZIP]

and only treats a place name as a municipality when it appears in its own comma segment or *after* the street
suffix. Geography is classified, never assumed:

    BOSTON          municipality is Boston / a Boston neighborhood (or absent) and ZIP is a Boston ZIP
    OUTSIDE_BOSTON  another municipality, another state, or a non-Boston ZIP
    AMBIGUOUS       conflicting ZIPs, Boston name with non-Boston ZIP, or a ZIP shared with a neighbour town
                    without a municipality
    UNKNOWN         neither municipality nor ZIP

The Boston ZIP set comes from the FY2026 assessment data ZIP distribution probed on 2026-12-10
(data/manifests/probes/ckan_assessment_zip_distribution.json): ZIPs with ≥ 50 parcels are Boston ZIPs; ZIPs with a
handful of Boston parcels that mostly belong to neighbouring towns are "shared".
Street names use the assessment dataset's uppercase + abbreviated-suffix style ("COMMONWEALTH AV").
"""
from __future__ import annotations

import re
import unicodedata

from app.schemas.listing import NormalizedAddress

BOSTON_ZIPS = frozenset({
    "02108", "02109", "02110", "02111", "02113", "02114", "02115", "02116", "02118", "02119", "02120", "02121",
    "02122", "02124", "02125", "02126", "02127", "02128", "02129", "02130", "02131", "02132", "02134", "02135",
    "02136", "02199", "02210", "02215",
})
# Few Boston parcels; mostly other municipalities (Chestnut Hill/Newton/Brookline/Dedham) or PO-box/unique ZIPs.
SHARED_ZIPS = frozenset({"02026", "02133", "02137", "02146", "02201", "02219", "02445", "02446", "02458", "02467"})

_SUFFIX = {
    "AVENUE": "AV", "AVE": "AV", "AV": "AV", "STREET": "ST", "ST": "ST", "ROAD": "RD", "RD": "RD",
    "BOULEVARD": "BL", "BLVD": "BL", "PLACE": "PL", "PL": "PL", "TERRACE": "TE", "TER": "TE",
    "COURT": "CT", "CT": "CT", "SQUARE": "SQ", "SQ": "SQ", "PARK": "PK", "PK": "PK",
    "LANE": "LA", "LN": "LA", "DRIVE": "DR", "DR": "DR", "WAY": "WY", "WY": "WY", "HIGHWAY": "HW",
    "CIRCLE": "CI", "CIR": "CI", "ROW": "RO", "WHARF": "WH", "PARKWAY": "PW", "PKWY": "PW",
}
BOSTON_NEIGHBORHOODS = frozenset({
    "ALLSTON", "BRIGHTON", "CHARLESTOWN", "DORCHESTER", "EAST BOSTON", "HYDE PARK", "JAMAICA PLAIN", "JP",
    "MATTAPAN", "MISSION HILL", "ROSLINDALE", "ROXBURY", "SOUTH BOSTON", "WEST ROXBURY", "BACK BAY", "BEACON HILL",
    "FENWAY", "SOUTH END", "NORTH END", "CHINATOWN", "WEST END", "DOWNTOWN", "SEAPORT", "BOSTON",
})
_OTHER_MUNICIPALITIES = frozenset({
    "CAMBRIDGE", "SOMERVILLE", "BROOKLINE", "NEWTON", "QUINCY", "MEDFORD", "MALDEN", "EVERETT", "CHELSEA",
    "REVERE", "WATERTOWN", "WALTHAM", "ARLINGTON", "BELMONT", "MILTON", "DEDHAM", "NEEDHAM", "WINTHROP",
    "LEXINGTON", "WELLESLEY", "SALEM", "LYNN", "BRAINTREE", "WORCESTER", "LOWELL", "CHESTNUT HILL", "NEWTON CENTRE",
})
_STATES = {"MA": "MA", "MASS": "MA", "MASSACHUSETTS": "MA"}
_OTHER_STATE = re.compile(r"^(?:NY|NJ|CT|RI|NH|VT|ME|CA|TX|FL|IL|PA|NEW YORK|CONNECTICUT|RHODE ISLAND)$")
_UNIT_RE = re.compile(r"(?:\b(?:APT|APARTMENT|UNIT|STE|SUITE|RM|ROOM)\b\.?|#)\s*([A-Z0-9-]{1,8})\b")
_ZIP_RE = re.compile(r"\b(\d{5})(?:-\d{4})?\b")
_NUMBER_RE = re.compile(r"^\d+[A-Z]?(?:-\d+[A-Z]?)?$")


def _clean(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).upper()
    s = re.sub(r"[^\w#,\s-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _place(name: str) -> tuple[str | None, str | None]:
    """Return (municipality, neighborhood) for a recognised place name, else (None, None)."""
    if name in BOSTON_NEIGHBORHOODS:
        return "BOSTON", (None if name == "BOSTON" else name)
    if name in _OTHER_MUNICIPALITIES:
        return name, None
    return None, None


def normalize_address(raw: str, zip_code: str | None = None) -> NormalizedAddress:
    text = _clean(raw)
    notes: list[str] = []
    unit = None
    if m := _UNIT_RE.search(text):
        unit = m.group(1)
        text = (text[: m.start()] + text[m.end():]).strip()

    embedded_zip = None
    multi_zip_conflict = False
    # Only 5-digit tokens after the leading house number are ZIPs ("99999 Commonwealth Ave, 02116"); several
    # different embedded ZIPs are a conflict (review M9).
    zip_matches = [m for m in _ZIP_RE.finditer(text) if m.start() > 0]
    if zip_matches:
        embedded_zip = zip_matches[-1].group(1)
        multi_zip_conflict = len({m.group(1) for m in zip_matches}) > 1
        for zm in reversed(zip_matches):
            text = (text[: zm.start()] + " " + text[zm.end():]).strip()

    segments = [re.sub(r"\s+", " ", s).strip() for s in text.split(",")]
    segments = [s for s in segments if s]
    state = None
    other_state = False
    municipality = neighborhood = None

    # Trailing state token(s) in any segment
    cleaned: list[str] = []
    for idx, seg in enumerate(segments):
        toks = seg.split()
        # In the street line only MA/Massachusetts is stripped: "CT" there is a street suffix (Court), not
        # Connecticut (review M9). Other states are recognised only in later segments.
        while toks and (toks[-1] in _STATES or (idx > 0 and _OTHER_STATE.match(toks[-1]))):
            if toks[-1] in _STATES:
                state = "MA"
            else:
                other_state = True
                state = toks[-1]
            toks.pop()
        if toks:
            cleaned.append(" ".join(toks))
    segments = cleaned or [""]

    street_seg = segments[0]
    unknown_places = []
    for seg in segments[1:]:
        mun, nb = _place(seg)
        if mun:
            municipality = municipality or mun
            neighborhood = neighborhood or nb
        elif seg:
            unknown_places.append(seg)

    tokens = street_seg.split()
    number = tokens.pop(0) if tokens and _NUMBER_RE.match(tokens[0]) else None
    # A place name *after* the last street suffix (single-segment input) is a municipality/neighborhood.
    suffix_positions = [i for i, t in enumerate(tokens) if t in _SUFFIX]
    if suffix_positions and suffix_positions[-1] < len(tokens) - 1:
        tail = " ".join(tokens[suffix_positions[-1] + 1:])
        mun, nb = _place(tail)
        if mun:
            municipality = municipality or mun
            neighborhood = neighborhood or nb
            tokens = tokens[: suffix_positions[-1] + 1]
    elif not suffix_positions and len(tokens) >= 2:
        # Suffix-less street names ("12 Broadway Cambridge"): a known place in the last 1-2 tokens is the town.
        for n in (2, 1):
            if len(tokens) > n:
                mun, nb = _place(" ".join(tokens[-n:]))
                if mun:
                    municipality = municipality or mun
                    neighborhood = neighborhood or nb
                    tokens = tokens[:-n]
                    break
    if tokens and tokens[-1] in _SUFFIX:
        tokens[-1] = _SUFFIX[tokens[-1]]
    street = " ".join(tokens) or None
    if unknown_places and municipality is None:
        municipality = unknown_places[0]  # unrecognised town name: treated as outside Boston below
        notes.append(f"Unrecognised place name '{unknown_places[0]}'.")

    # ZIP reconciliation
    supplied = zip_code
    zip_conflict = bool(supplied and embedded_zip and supplied != embedded_zip) or multi_zip_conflict
    final_zip = supplied or embedded_zip
    if zip_conflict:
        notes.append("The address contains conflicting ZIP codes." if multi_zip_conflict else
                     f"ZIP in the address ({embedded_zip}) differs from the ZIP field ({supplied}).")

    # Geography classification
    if other_state:
        geography = "OUTSIDE_BOSTON"
    elif municipality and municipality != "BOSTON":
        geography = "OUTSIDE_BOSTON"
    elif zip_conflict:
        geography = "AMBIGUOUS"
    elif final_zip in BOSTON_ZIPS:
        geography = "BOSTON"
    elif final_zip in SHARED_ZIPS:
        geography = "BOSTON" if municipality == "BOSTON" else "AMBIGUOUS"
        if geography == "AMBIGUOUS":
            notes.append(f"ZIP {final_zip} is shared with neighbouring towns; add the city or neighborhood.")
    elif final_zip:
        geography = "AMBIGUOUS" if municipality == "BOSTON" else "OUTSIDE_BOSTON"
        if municipality == "BOSTON":
            notes.append(f"ZIP {final_zip} is not a Boston ZIP code.")
    elif municipality == "BOSTON":
        geography = "BOSTON"
        notes.append("No ZIP code: same-named streets in different neighborhoods cannot be ruled out.")
    else:
        geography = "UNKNOWN"

    parts = [p for p in [number, street] if p]
    normalized = " ".join(parts)
    if unit:
        normalized += f" UNIT {unit}"
    if final_zip:
        normalized += f", {final_zip}"
    return NormalizedAddress(
        raw=raw, street_number=number, street_name=street, unit=unit, zip_code=final_zip,
        municipality=municipality, neighborhood=neighborhood, state=state, zip_conflict=zip_conflict,
        geography=geography, normalized=normalized or _clean(raw),
        parse_complete=bool(number and street and final_zip and geography == "BOSTON"), notes=notes,
    )


def same_location(a: NormalizedAddress, b: NormalizedAddress) -> bool:
    """Building-level match (ignores unit). Requires number + street; ZIP must agree when both known."""
    if not (a.street_number and a.street_name and b.street_number and b.street_name):
        return False
    if a.zip_code and b.zip_code and a.zip_code != b.zip_code:
        return False
    return a.street_number == b.street_number and a.street_name == b.street_name


def same_unit(a: NormalizedAddress, b: NormalizedAddress) -> bool:
    return same_location(a, b) and (a.unit or "") == (b.unit or "")
