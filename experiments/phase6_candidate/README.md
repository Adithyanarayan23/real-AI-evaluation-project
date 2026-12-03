# Phase 6 Candidate Experiment — Clause-Grounded Two-Tier Structured Extraction (`experiments/phase6_candidate/`)

## Purpose

This directory contains an **isolated candidate experiment** implementing the single improvement proposed in Phase 5 (**Clause-Grounded Two-Tier Structured Skill Extraction**) to address **Pattern 1: Skill Under-Extraction** (`56 / 88` baseline errors).

All Phase 1–5 baseline datasets, rubrics, annotations, and evaluation outputs in `data/`, `evaluation/`, `results/`, and `docs/` remain **100% untouched** and SHA-256 verified before and after execution.

---

## Execution Mode & Methodological Transparency

- **Offline Deterministic Implementation (`offline_deterministic_clause_extractor`):** Because no external LLM API keys or original baseline model weights exist in this offline workspace (`model_tags` in `data/job-descriptions-tagged.csv` were pre-computed), [`run_candidate_experiment.py`](./run_candidate_experiment.py) implements a deterministic, general-purpose **Clause-Grounded Two-Tier NLP Extractor** alongside the reference LLM structured-output prompt specification in [`candidate_config.json`](./candidate_config.json). No fabricated or simulated LLM responses are used.
- **Benchmark Scope (`JD001`–`JD050`):** Evaluated on `JD001`–`JD050` as a **development/regression benchmark** — **not** an independent held-out test set.

---

## How the Extraction Pipeline Works

1. **Input Isolation:** Reads only `jd_id`, `title`, and `description` (`company` and opening role-announcement echoes are excluded from skill extraction so employer-industry words cannot leak unsupported skills, while skills present only in `title` are recorded under `basis="title_only"` and overridden whenever a body clause mentions the skill).
2. **Clause Segmentation & Modality Classification:** Splits `description` into sentence-level clauses (and mixed-modality sub-clauses) and classifies each segment using general English word-boundary cues (`required` vs. `optional` triggered by `Nice to have`, `Bonus: ...`, `Bonus if/for/when/to ...`, `is a plus`, `preferred`, etc., vs. `excluded_metadata` / `excluded_boilerplate` / `excluded_negated`, plus span-level negation scopes and coordinated list tier propagation).
3. **Comprehensive Longest-Span Taxonomy Matching:** Scans every active clause left-to-right against the 54 canonical skills (`data/skill-list.csv`) and 6 locked aliases (`evaluation/normalization-map.json`) using non-overlapping whole-token boundaries so multi-skill lists never truncate early and multi-word skills (e.g., `User Research`, `Social Media Marketing`) never split into partial tokens.
4. **Strict Output Validation (`validate_structured_prediction`):** Verifies output schema, valid tier membership, verbatim `evidence_clause` traceability against `description`, and closed-taxonomy resolution. Unmappable or ungrounded items are rejected cleanly (logged in `rejected_items`) and never silently repaired.

---

## Directory Contents

- **[`candidate_config.json`](./candidate_config.json)** — General word-boundary modality rules, isolated `dataset_specific_rules` (`enabled_by_default: false`), Phase 5 success thresholds, and the reference LLM structured JSON prompt template.
- **[`run_candidate_experiment.py`](./run_candidate_experiment.py)** — Reproducible experiment script evaluating both general rules (`dataset_specific_rules=OFF`) and dataset-specific rules (`ON`), verifying baseline outputs against [`results/manifest.json`](../../results/manifest.json).
- **[`test_extractor.py`](./test_extractor.py)** — Plain-`assert` stress test suite covering verb `"excel"`, `"R&D"`, `"postgres sql"`, title-only skills, bullets/newlines, lowercase coordinated skills, `"preferred, not required"`, hard negations, and paraphrased duties.
- **[`candidate_predictions.json`](./candidate_predictions.json)** — Structured two-tier output for `JD001`–`JD050` (`required_skills`, `optional_skills`, `title_only_skills`, `combined_canonical_skills`, per-skill `evidence` with `basis` in `clause | title_only`, `rejected_items`, and `validation_status`).
- **[`candidate_metrics.json`](./candidate_metrics.json)** — Full candidate metrics, baseline-vs-candidate deltas, success-criteria checks, error breakdown, and upstream SHA-256 integrity hashes.
- **[`candidate_tier_metrics.json`](./candidate_tier_metrics.json)** — Tier-level recall counting a hit only when the predicted tier (`required|optional`) equals the gold tier (`optional_recall_by_tier = 1.0000` [`50/50`, `0/227` tier mismatches] in both general mode `OFF` and dataset-rules mode `ON` after adding general conditional/prepositional `"bonus"` cues; prior narrow `"bonus"` rules had `20/227` mismatches in `OFF`).
- **[`candidate_per_jd_metrics.csv`](./candidate_per_jd_metrics.csv)** — 50-row side-by-side per-JD comparison between the Phase 5 baseline and Phase 6 candidate.
- **[`run_heldout.py`](./run_heldout.py)** — Out-of-sample evaluation harness for human-created held-out JDs (`data/heldout/heldout-jds.csv` + `data/heldout/heldout-gold.csv`). Because the baseline model is not available for new JDs, only the candidate (general mode, `dataset_specific_rules` OFF) is evaluated, writing `results/heldout_metrics.json` without touching any 50-JD result (see [`docs/heldout-guide.md`](../../docs/heldout-guide.md)).
- **[`comparison_report.md`](../../docs/comparison_report.md)** — Detailed comparison of baseline vs. candidate metrics, error-pattern shifts, trade-offs, and limitations.

---

## Reproducing the Experiment

From the repository root, run:

```bash
python -m experiments.phase6_candidate.run_candidate_experiment
python -m experiments.phase6_candidate.test_extractor
python -m experiments.phase6_candidate.run_heldout
```
