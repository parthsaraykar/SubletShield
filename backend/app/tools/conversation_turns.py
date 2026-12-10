"""Split pasted conversation text into attributed turns.

Attribution policy (uncertainty is preserved, never resolved by guessing):
  * Explicit role labels -> HIGH confidence:  "Landlord:", "Owner:", "Agent:", "Broker:", "Manager:", "Host:",
    "Subletter:" -> LANDLORD;  "Me:", "I:", "Student:", "Tenant (me):", "You:" when the user wrote it? (no — "You"
    is ambiguous, so it is UNKNOWN) -> STUDENT.
  * A label equal to the landlord's name given in the form -> LANDLORD, MEDIUM confidence.
  * Unlabelled lines: LANDLORD with MEDIUM confidence only if the user declared messages_source=LANDLORD_ONLY;
    otherwise UNKNOWN with LOW confidence.
  * Any other label ("Alex:") -> UNKNOWN, LOW confidence (could be either side).
  * Unlabelled lines that directly follow a labelled line are treated as a continuation of that turn.
"""
from __future__ import annotations

import re

from app.schemas.enums import AttributionConfidence, MessagesSource, SpeakerRole
from app.schemas.listing import ConversationTurn

_LANDLORD_LABELS = {"LANDLORD", "OWNER", "AGENT", "BROKER", "MANAGER", "PROPERTY MANAGER", "HOST", "SUBLETTER",
                    "LANDLADY", "REALTOR", "LEASING OFFICE", "LEASING AGENT"}
# "Tenant"/"Renter" are NOT student labels: in a sublet the current tenant is usually the person renting it out.
_STUDENT_LABELS = {"ME", "I", "STUDENT", "MYSELF", "YOU (ME)"}
_THIRD_PARTY_LABELS = {"ROOMMATE", "FRIEND", "PARENT", "MOM", "DAD"}
# Leading chat-export prefixes such as "[10:32 AM]", "10:32", "10:32 PM -", "12/09/2026, 10:32 -".
_PREFIX_RE = re.compile(r"^\s*(?:\[[^\]]{0,30}\]\s*|\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4},?\s*)?"
                        r"(?:\d{1,2}:\d{2}(?::\d{2})?\s*(?:[AaPp]\.?[Mm]\.?)?\s*[-–]?\s*)?")
_LABEL_RE = re.compile(r"^([A-Za-z][A-Za-z .'()-]{0,30}?)\s*[:：]\s*(.*)$")
MAX_TURNS = 10_000  # messages_text is capped at 20,000 chars, so this is never reached in practice


def _tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[^A-Z]+", name.upper()) if len(t) >= 2}


def parse_turns(text: str, source: MessagesSource, landlord_name: str | None,
                source_prefix: str = "messages_text") -> list[ConversationTurn]:
    """Never truncates content. Unlabelled lines that follow a *labelled* turn start a new UNKNOWN/LOW turn
    (Phase 2 review H1: a landlord line pasted after "Me: ..." must not be absorbed into the student's turn),
    except when continuing an unlabelled turn, or a landlord turn when the user declared LANDLORD_ONLY."""
    turns: list[ConversationTurn] = []
    landlord_tokens = _tokens(landlord_name) if landlord_name else set()
    current: dict | None = None

    def flush() -> None:
        nonlocal current
        if current and current["content"].strip() and len(turns) < MAX_TURNS:
            turns.append(ConversationTurn(
                id=f"t{len(turns) + 1}", speaker=current["speaker"], content=current["content"].strip(),
                source_ref=f"{source_prefix}:line:{current['line']}", attribution_confidence=current["conf"],
                attribution_basis=current["basis"]))
        current = None

    for i, raw_line in enumerate(text.splitlines(), start=1):
        if not raw_line.strip():
            continue
        line = _PREFIX_RE.sub("", raw_line, count=1)
        m = _LABEL_RE.match(line)
        label = m.group(1).strip().upper() if m else None
        if m and label is not None:
            body = m.group(2)
            if label in _LANDLORD_LABELS:
                spk, conf, basis = SpeakerRole.LANDLORD, AttributionConfidence.HIGH, f"explicit label '{label.title()}'"
            elif label in _STUDENT_LABELS:
                spk, conf, basis = SpeakerRole.STUDENT, AttributionConfidence.HIGH, f"explicit label '{label.title()}'"
            elif label in _THIRD_PARTY_LABELS:
                spk, conf, basis = SpeakerRole.THIRD_PARTY, AttributionConfidence.HIGH, "explicit third-party label"
            elif landlord_tokens and _tokens(label) and _tokens(label) <= landlord_tokens:
                spk, conf, basis = SpeakerRole.LANDLORD, AttributionConfidence.MEDIUM, "label matches landlord name"
            elif len(label.split()) <= 3 and not re.search(r"\d", label):
                spk, conf = SpeakerRole.UNKNOWN, AttributionConfidence.LOW
                basis = f"unrecognised label '{label.title()}'"
            else:
                m = None  # looks like ordinary text containing a colon
        if m:
            flush()
            current = {"speaker": spk, "conf": conf, "basis": basis, "content": body, "line": i, "labelled": True}
            continue
        if current is not None:
            continues = (not current["labelled"]) or (
                source == MessagesSource.LANDLORD_ONLY and current["speaker"] == SpeakerRole.LANDLORD)
            if continues:
                current["content"] += "\n" + line
                continue
            flush()
            current = {"speaker": SpeakerRole.UNKNOWN, "conf": AttributionConfidence.LOW, "content": line, "line": i,
                       "basis": "unlabelled line after a labelled message (speaker unknown)", "labelled": False}
            continue
        if source == MessagesSource.LANDLORD_ONLY:
            spk, conf, basis = (SpeakerRole.LANDLORD, AttributionConfidence.MEDIUM,
                                "user declared all text is from the landlord")
        else:
            spk, conf, basis = SpeakerRole.UNKNOWN, AttributionConfidence.LOW, "unlabelled text"
        current = {"speaker": spk, "conf": conf, "basis": basis, "content": line, "line": i, "labelled": False}
    flush()
    return turns
