"""Text normalization applied BEFORE any check, and the normalized text is what gets rendered (review V2-C1):
what is checked is exactly what is shown.
  * NFKC (fullwidth / superscript digits -> ASCII, "…" -> "...", compatibility forms)
  * format/zero-width characters (Unicode category Cf) removed
  * newlines, bullets and missing spaces after sentence punctuation become sentence boundaries
Mixed-script text (Cyrillic/Greek/other letters that can impersonate Latin) is reported as obfuscation.
"""

from __future__ import annotations

import re
import unicodedata

_BULLETS = re.compile(r"\s*(?:\n|\r|•|●|▪|^\s*[-*]\s)+\s*")
_GLUED = re.compile(r"(?<=[a-z0-9)\]\"'])([.!?])(?=[A-Z])")  # "pay.Wire" -> "pay. Wire"; keeps "ftc.gov", "U.S."
_HYPHEN_WORD = re.compile(r"(?<=[A-Za-z])-(?=[A-Za-z])")


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = _BULLETS.sub(". ", t)
    t = _GLUED.sub(r"\1 ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"(?:\.\s*){2,}(?=\s|$)", ". ", t).strip()
    return t


def for_matching(text: str) -> str:
    """Extra folding for policy matching only: hyphenated words split ("low-risk" -> "low risk")."""
    return _HYPHEN_WORD.sub(" ", text)


def obfuscated(text: str) -> bool:
    """True if letters from a non-Latin script appear (homoglyph risk) or Cf characters were present."""
    if any(unicodedata.category(ch) == "Cf" for ch in text):
        return True
    for ch in unicodedata.normalize("NFKC", text):
        if ch.isalpha() and not ("LATIN" in unicodedata.name(ch, "") or ch.isascii()):
            return True
    return False
