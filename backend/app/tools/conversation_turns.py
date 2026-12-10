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
_STUDENT_LABELS = {"ME", "I", "STUDENT", "TENANT", "RENTER", "MYSELF"}
_THIRD_PARTY_LABELS = {"ROOMMATE", "FRIEND", "PARENT", "MOM", "DAD"}
_LABEL_RE = re.compile(r"^\s*(?:\[[^\]]{0,25}\]\s*)?([A-Za-z][A-Za-z .'()-]{0,30}?)\s*[:：]\s*(.*)$")
MAX_TURNS = 200


def _tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[^A-Z]+", name.upper()) if len(t) >= 2}


def parse_turns(text: str, source: MessagesSource, landlord_name: str | None,
                source_prefix: str = "messages_text") -> list[ConversationTurn]:
    turns: list[ConversationTurn] = []
    landlord_tokens = _tokens(landlord_name) if landlord_name else set()
    current: dict | None = None

    def flush() -> None:
        nonlocal current
        if current and current["content"].strip() and len(turns) < MAX_TURNS:
            turns.append(ConversationTurn(
                id=f"t{len(turns) + 1}", speaker=current["speaker"], content=current["content"].strip()[:5000],
                source_ref=f"{source_prefix}:line:{current['line']}", attribution_confidence=current["conf"],
                attribution_basis=current["basis"]))
        current = None

    for i, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        m = _LABEL_RE.match(line)
        label = m.group(1).strip().upper().removesuffix(" (ME)") if m else None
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
            current = {"speaker": spk, "conf": conf, "basis": basis, "content": body, "line": i}
            continue
        if current is not None:  # continuation of the previous turn (labelled or unlabelled)
            current["content"] += "\n" + line
            continue
        if source == MessagesSource.LANDLORD_ONLY:
            spk, conf, basis = (SpeakerRole.LANDLORD, AttributionConfidence.MEDIUM,
                                "user declared all text is from the landlord")
        else:
            spk, conf, basis = SpeakerRole.UNKNOWN, AttributionConfidence.LOW, "unlabelled text"
        current = {"speaker": spk, "conf": conf, "basis": basis, "content": line, "line": i}
    flush()
    return turns
