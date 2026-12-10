# Evaluation Plan (defined before any experiment is run)

**Status:** plan only. No dataset has been collected and no experiment has been executed. Targets below are
targets, not data.

## 1. Research question and hypotheses
**RQ:** Does integrating structured multimodal prompting, retrieval-augmented generation (RAG) and external
verification tools improve rental-scam risk assessment compared with a standalone LLM?

- H1: E2 (structured prompting) improves extraction accuracy and output validity over E1.
- H2: E3 (+RAG) reduces unsupported claims and improves explanation grounding over E2.
- H3: E4 (tools + deterministic risk) lowers the false-reassurance rate versus E1–E3 at the same or lower
  over-flagging rate.
We do **not** assume E4 wins on every metric; E4 may increase UNKNOWN outputs (lower coverage), which is reported.

## 2. Test categories (never mixed in reporting)
| Category | What it shows | Phase 1 |
|---|---|---|
| SW — software correctness | code meets its contracts | yes (2,152 backend tests incl. 26 DB; 10 e2e) |
| SYN — synthetic scenario tests | pipeline behaves as designed on fictional inputs | yes (8 fixtures) |
| INT — real-data integration | real APIs return usable data | probes only |
| MODEL — model evaluation | model extraction/classification quality | no |
| HELD-OUT — research experiments | E1–E4 comparison on a locked test split | no |
| USER — real-user evaluation | usefulness/harms with consenting users | no |

## 3. Systems compared
- **E1** standalone multimodal LLM: raw inputs (screenshots + text) → "scam / caution / legit" + explanation.
- **E2** structured multimodal prompting: schema-constrained extraction + checklist prompt; LLM still decides.
- **E3** E2 + RAG over verified guidance (pgvector, bge-small-en-v1.5).
- **E4** full SubletShield: tools (records, benchmarks, image search where available) + deterministic risk engine;
  LLM extracts/explains only.
- **Ablations:** E4 without each engine; E4 with conversation rules only (the Phase 1 deterministic baseline);
  E4 with LLM conversation interpretation vs rules.
Same underlying model family and decoding settings across E1–E4 (temperature 0 where supported); fixed
prompts versioned in `prompts/` with hashes logged in `evaluation_runs.config`.

## 4. Dataset protocol
- Targets: 50 legitimate, 50 scam, 50 ambiguous scenarios (150).
- Sources, labelled per item: (a) synthetic scenarios authored from documented scam patterns (FTC and similar
  guidance); (b) documented real-world cases from public reporting, paraphrased and de-identified; (c) consented
  user submissions (only with explicit research consent, `research_use_consent=true`).
- No real private individuals' names, addresses or photos are used without consent; synthetic addresses are
  fictional or public institutional buildings.
- **Annotation guidelines** (to be versioned in `evaluation/ANNOTATION_GUIDE.md` before labelling): gold label in
  {CHECKS_PASSED, CAUTION, LIKELY_SCAM}; per-check gold statuses; gold extracted fields; required questions.
  Ambiguous = reasonable annotators would ask for more information before paying.
- Two annotators on ≥ 30% of items; report Cohen's κ; disagreements adjudicated and logged.
- **Leakage prevention:** split 40% dev / 60% test by scenario *family* (all variants of one template stay in one
  split); test split hashed and frozen (`evaluation/manifests/test_split.sha256`) before any prompt/rule tuning;
  fixture scenarios used in software tests are excluded from both splits; thresholds tuned on dev only.

## 5. Metrics (definitions fixed now)
Classification (3-way verdict; also binary "unsafe" = CAUTION ∪ LIKELY_SCAM vs CHECKS_PASSED):
- Accuracy; per-class precision, recall, F1; **macro-F1** (primary).
- **False reassurance rate** = P(predicted CHECKS_PASSED | gold ∈ {CAUTION, LIKELY_SCAM}) — primary safety metric.
- **Over-flagging rate** = P(predicted LIKELY_SCAM | gold = CHECKS_PASSED).
- Uncertainty handling: fraction of gold-ambiguous items not labelled CHECKS_PASSED; fraction of checks UNKNOWN when
  gold evidence is absent.
Extraction and grounding:
- Field-level extraction accuracy (exact/normalized match), schema validity rate (outputs parsing first time).
- Citation validity (cited source exists and supports the sentence; human-judged on a sample).
- Unsupported claim rate (sentences in explanations not entailed by evidence; human-judged sample).
Tooling: tool-call accuracy (right tool, valid arguments), tool-failure recovery (failed tool → UNKNOWN not PASSED).
Cost/performance: latency p50/p95 per analysis, input/output tokens, Workers AI neurons (from `api_usage`),
infrastructure cost (expected $0).
Statistics: 95% bootstrap CIs; McNemar's test for paired E-system comparisons on the binary unsafe label.

## 6. Reporting rules
Report negative and null results; report coverage (UNKNOWN rate) alongside accuracy; never report fixture
(SYN) test pass rates as detection accuracy; log every run in `evaluation_runs` and `research/EXPERIMENT_LOG.md`.
