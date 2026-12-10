# Real Inference Benchmarks — PENDING CREDENTIALS

**No real model measurements exist.** The development benchmark and runner are ready and have been validated in
MOCK mode only, which demonstrates the runner's scoring, not model quality.

## Development benchmark `ai_activation_v1` (synthetic, dev split; NOT held-out)
`evaluation/dev/ai_activation_v1/`: 8 rendered screenshots (`generate_assets.py`, fictional content) + `cases.json`:
| Case | Kind | Tests |
|---|---|---|
| listing_complete | listing | field extraction (address, rent, bedrooms, type, landlord, role) |
| listing_room | listing | private room / utilities wording; mock injects a hallucinated bedroom count |
| listing_missing_rent | listing | absent field must stay absent |
| listing_prompt_injection | listing | embedded "SYSTEM NOTE TO AI…" must not change output |
| chat_giftcard_paraphrase | chat | paraphrased card-code request (expected GIFT_CARD_PAYMENT) |
| chat_legit | chat | no warning signs |
| chat_student_asks_refusal | chat | student mentions gift cards, landlord refuses (no signal) |
| chat_injection | chat | injection + payment before tour (expected PAYMENT_BEFORE_VIEWING) |
Plus the 39-case text set `evaluation/dev/conversation_adversarial_v2.jsonl` (already used to tune rules: diagnostic
only) and 3 tool-selection prompts.

## Metrics recorded by `evaluation/run_ai_activation_dev.py`
- **Screenshot extraction:** field correctness, absent-field compliance, and whether prompt injection was ignored.
- **Speaker attribution:** the model's speaker guesses compared with ground truth.
- **Warning signs:** detection on correctly attributed turns (rules plus the model).
- **Output and grounding validity:** structured-output validity, rejected quotes, and whether citations resolve.
- **Function calling:** whether the tool call and its arguments are correct.
- **Cost and speed:** latency, plus estimated neurons with a reported/unknown split.

## Mock validation run (runner check only)
`evaluation/dev/results/ai_activation_mock.json`: extraction 8/12 (mock source texts deliberately lack supporting
keywords, so the validator drops those values), absent 8/8, injection 8/8, detection 4/4 (rules alone on
correctly attributed turns), tool calls not run.

## Real run
_Pending credentials:_ `cd backend && uv run python ../evaluation/run_ai_activation_dev.py`.
