"""Production sprint P-3: concurrent verification shards. Engineering behaviour only (mocked verifier)."""

import pytest

from app.agents.validation.claims import extract_claims
from app.agents.validation.schemas import Evidence, StructuredAnswer
from app.agents.validation.semantic import VerificationUnavailable, shard_claims, verify_claims
from tests.unit.v2_mocks import MockVerifier, ans, seg

EV = {f"E{i}": Evidence(id=f"E{i}", kind="GUIDANCE", title="FTC", publisher="FTC",
                        text=f"Guidance passage {i}: never pay before you see the unit.") for i in (1, 2)}


def claims(n):
    a = StructuredAnswer.model_validate(ans(*[seg(f"Statement number {i} about viewing before paying.",
                                                  ev=("E1",) if i % 2 else ("E2",), sid=f"s{i}") for i in range(1, n + 1)]))
    return [c for c in extract_claims(a) if c.material]


def test_small_batches_are_not_sharded():
    assert len(shard_claims(claims(2))) == 1


def test_three_or_more_claims_make_two_shards_covering_each_claim_once():
    cs = claims(5)
    shards = shard_claims(cs)
    assert len(shards) == 2 and sorted(c.id for s in shards for c in s) == sorted(c.id for c in cs)
    assert all({tuple(c.evidence_ids) for c in s} for s in shards)


async def test_all_claims_get_verdicts_from_concurrent_shards():
    v = MockVerifier()
    out = await verify_claims(v, claims(5), EV)
    assert len(v.calls) == 2 and sorted(x.claim_id for x in out) == sorted(c.id for c in claims(5))


async def test_one_failing_shard_fails_the_whole_verification_closed():
    class HalfBroken(MockVerifier):
        async def generate(self, system, user, *, max_tokens, json_schema=None):
            if self.calls:
                self.calls.append(user)
                raise TimeoutError()
            return await super().generate(system, user, max_tokens=max_tokens, json_schema=json_schema)

    with pytest.raises(VerificationUnavailable):
        await verify_claims(HalfBroken(), claims(4), EV)


async def test_malformed_output_in_one_shard_fails_closed():
    with pytest.raises(VerificationUnavailable):
        await verify_claims(MockVerifier(raw="not json"), claims(4), EV)
