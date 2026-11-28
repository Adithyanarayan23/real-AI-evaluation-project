# Evaluation Design & Ground Truth (`evaluation/`)

## Purpose

This directory houses the **evaluation methodology, annotation guidelines, normalization policy, and human-verified ground-truth skill labels** used as the benchmark for scoring the AI skill-tagging model.

Keeping evaluation rules and reference labels in `evaluation/` separates normative human judgment ("what counts as a valid skill tag for a job description?") from raw inputs (`data/`) and automated metric calculation (`src/`).

> **Current Status — Phase 4 Complete (Ground-Truth Annotations Created & Validated):** [`evaluation-rubric.md`](./evaluation-rubric.md) and [`normalization-map.json`](./normalization-map.json) are locked (Phase 3), and all 50 job descriptions have been annotated model-blind in [`data/gold-standard-annotations.json`](../data/gold-standard-annotations.json) and [`data/gold-standard-annotations.csv`](../data/gold-standard-annotations.csv), with methodology and adjudications logged in [`annotation-log.md`](./annotation-log.md). Model scoring (Precision/Recall/F1) has not started yet.

---

## Current Contents

- **[`evaluation-rubric.md`](./evaluation-rubric.md) *(Phase 3 — Locked)*** — Authoritative ground-truth and model evaluation rubric defining:
  - Closed-world taxonomy constraints (`data/skill-list.csv`).
  - Rules for True Positives, False Positives, and False Negatives.
  - Synonym/alias normalization policy vs. deliberate non-merges (`API`, `Social Media`, `Communication`, and distinct sibling skills).
  - Inclusion policy and rationale for Required vs. Optional/Bonus/Nice-to-Have skills ($G_i = G_i^{\text{req}} \cup G_i^{\text{opt}}$ with `requirement_tier` tracking).
  - Ambiguity resolution rules (broad phrases, strict duty entailment, boilerplate, company-name leakage, negation vs. hedged `"is a plus, not a must"`) and the 5-step resolution procedure.
  - Metric formulas (TP, FP, FN, Precision, Recall, F1, zero-denominator handling, primary micro-averaged aggregation, and supplementary views).
  - Model-blind manual annotation workflow for all 50 JDs.
- **[`normalization-map.json`](./normalization-map.json) *(Phase 3 — Locked)*** — Machine-readable 6-entry canonical alias table (`Excel`, `Financial Modeling`, `JS`, `ML`, `Node`, `Postgres`) and explicit non-equivalences.
- **[`annotation-log.md`](./annotation-log.md) *(Phase 4 — Complete)*** — Record of the model-blind annotation process, summary ground-truth counts (`228` annotations across `45` canonical skills), key borderline adjudications (`JD012`, `JD013`, `JD024`, `JD029`, `JD030`, `JD033`, `JD038`, `JD047`, `JD050`), and validation results from [`src/validate_annotations.py`](../src/validate_annotations.py). *(Note: The ground-truth data tables themselves are stored at [`data/gold-standard-annotations.json`](../data/gold-standard-annotations.json) and [`data/gold-standard-annotations.csv`](../data/gold-standard-annotations.csv).)*

---

## How These Files Fit Into the Project

```text
data/job-descriptions-tagged.csv ──┐
                                   ├──► [Phase 2 Human Rubric & Labeling] ──► evaluation/ground-truth-labels.*
data/skill-list.csv ───────────────┘                                                  │
                                                                                      ▼
                                               src/ evaluation scripts compare predictions vs. ground truth
```

- **Upstream dependency:** Relies on `data/job-descriptions-tagged.csv`, `data/skill-list.csv`, and the factual vocabulary observations from the Phase 1 dataset audit in `analysis/`.
- **Downstream consumers:** Consumed by scoring scripts in `src/` to generate metrics in `results/` and per-job discrepancy tables analyzed in `analysis/`.

---

## Expected Workflow & Quality Standards

1. **Wait for Dataset Audit:** Do not finalize labeling rules before inspecting actual column schemas, delimiter conventions, and vocabulary quirks in Phase 1.
2. **Define Rubric Before Labeling:** Document inclusion and exclusion rules first so all 50 job descriptions are annotated consistently rather than ad hoc.
3. **Strict Taxonomy Validation:** Every skill recorded in the ground-truth file must match a valid entry in `data/skill-list.csv` — validated programmatically so typos in manual annotation cannot distort evaluation metrics.
4. **Evidence Traceability:** Borderline inclusion/exclusion decisions should record short notes referencing the job description text so an independent reviewer can audit why a label was included or omitted.
