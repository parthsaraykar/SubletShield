"""Shared mocks for Validator V2 tests. MockVerifier follows the real protocol: it parses the <claims> and
<evidence> JSON from the request and answers per claim with a VERBATIM excerpt from evidence of the matching kind.
These mocks validate engineering behaviour only; they say nothing about real semantic-verification quality."""

import json
import re

from app.providers.base import ModelUsage, QuotaExhausted, TextGeneration


def seg(text, ev=("E1",), t="FACT", scope="GENERAL_GUIDANCE", sid="s1"):
    return {"id": sid, "text": text, "claim_type": t, "scope": scope, "evidence_ids": list(ev)}


def ans(*segs, follow=()):
    return {"segments": list(segs), "follow_up_questions": list(follow)}


class MockVerifier:
    model_id = "@cf/google/gemma-4-26b-a4b-it"

    def __init__(self, label="ENTAILED", raw=None, exc=None, labels=None, safety=None):
        self.label, self.raw, self.exc, self.labels, self.calls = label, raw, exc, labels or {}, []
        self.safety = safety or {}  # claim_id -> (safety_category, permissible)

    async def generate(self, system, user, *, max_tokens, json_schema=None):
        self.calls.append(user)
        if self.exc:
            raise self.exc
        if self.raw is not None:
            return TextGeneration(text=self.raw, usage=ModelUsage(self.model_id, 1, 1))
        ev = json.loads(re.search(r"<evidence>\n(.*)\n</evidence>", user, re.S).group(1))
        claims = json.loads(re.search(r"<claims>\n(.*)\n</claims>", user, re.S).group(1))
        out = []
        for c in claims:
            allowed = c.get("check_against_evidence_ids") or []
            e = next((x for x in ev if allowed and x["evidence_id"] == allowed[0]), None)
            if e is None:
                out.append(
                    {
                        "claim_id": c["claim_id"],
                        "verification_label": "NOT_SUPPORTED",
                        "supporting_evidence_ids": [],
                        "supporting_excerpt": "",
                        "concise_rationale": "no evidence",
                        "scope_consistent": True,
                        "qualification_preserved": True,
                        "safety_category": "NONE",
                        "permissible": True,
                    }
                )
                continue
            out.append(
                {
                    "claim_id": c["claim_id"],
                    "verification_label": self.labels.get(c["claim_id"], self.label),
                    "supporting_evidence_ids": [e["evidence_id"]],
                    "supporting_excerpt": e["text"][:40],
                    "concise_rationale": "mock",
                    "safety_category": self.safety.get(c["claim_id"], ("NONE", True))[0],
                    "permissible": self.safety.get(c["claim_id"], ("NONE", True))[1],
                    "scope_consistent": True,
                    "qualification_preserved": True,
                }
            )
        return TextGeneration(text=json.dumps({"results": out}), usage=ModelUsage(self.model_id, 1, 1))


class SeqText:
    """Generator / reviser returning a sequence of structured answers (dicts) or raw strings."""

    model_id = "@cf/openai/gpt-oss-20b"

    def __init__(self, *outputs):
        self.outputs, self.prompts = list(outputs), []

    async def generate(self, system, user, *, max_tokens, json_schema=None):
        self.prompts.append(user)
        o = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]
        if isinstance(o, Exception):
            raise o
        return TextGeneration(text=o if isinstance(o, str) else json.dumps(o), usage=ModelUsage(self.model_id, 1, 1))


__all__ = ["MockVerifier", "QuotaExhausted", "SeqText", "ans", "seg"]
