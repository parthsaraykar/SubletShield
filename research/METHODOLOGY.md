# Methodology

## Engineering methodology (applied in Phase 1)
Inspect → requirements/constraints → decomposition → official documentation → compare alternatives → simplest
reliable option → acceptance criteria → implement → execute tests → adversarial review → fix → re-test → document.
Each milestone is logged in `docs/MASTER_PROGRESS_REPORT.md` with errors, root causes and fixes.

## System methodology
SubletShield separates **evidence gathering** (engines over typed provider interfaces), **decision** (deterministic,
versioned rules) and **communication** (template-grounded text; LLM explanations in Phase 2 cannot change the
verdict). Every claim in a report is traceable to an evidence item with stance, relevance, quality and provenance.
See `docs/ARCHITECTURE.md`.

## Experimental methodology
Fully specified in `docs/EVALUATION_PLAN.md` (RQ, hypotheses H1–H3, systems E1–E4 and ablations, dataset protocol
with family-level dev/test split and frozen test hash, annotation with inter-annotator agreement, metric
definitions including false-reassurance and over-flagging rates, bootstrap CIs and McNemar's test).

## Validity threats (initial)
- Synthetic scenarios may encode the designer's own assumptions → mix in documented real-world cases; separate
  annotators from rule designers where possible.
- Rule thresholds tuned on the same data used for testing → tune on dev only.
- Model/version drift on hosted inference → log model ids and dates per run.
- Free-tier limits constrain sample sizes and repeated runs → budget runs in advance.
