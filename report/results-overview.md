# SkillLens — Quick Results Overview (5-Minute Reviewer Guide)

## 1. Project Overview

**SkillLens** evaluates an AI skill-extraction model that tags internship job descriptions for a student job-matching platform. Across **50 job descriptions** (`data/job-descriptions-tagged.csv`) and a **54-skill controlled taxonomy** (`data/skill-list.csv`), we audited the raw data, locked an explicit evaluation rubric and `6`-alias normalization map before scoring, created a **model-blind** ground-truth dataset with verbatim textual evidence (`228` gold skill instances: `178` required, `50` optional), diagnosed all `88` baseline errors, and tested an isolated deterministic **Clause-Grounded Two-Tier Extractor** proof of concept.

---

## 2. Baseline vs. Candidate Summary (`JD001`–`JD050` — Candidate Is an In-Sample Proof of Concept)

> **Important:** The candidate column (`227/228` TP, `0` FP, `1` FN) is an **in-sample proof of concept** run on the same 50 JDs analyzed in Phase 5—not held-out generalization evidence.

| Metric | Baseline (Normalized) | Baseline (Strict Raw) | Candidate (In-Sample Proof of Concept) | Delta (In-Sample PoC − Baseline Norm) |
| :--- | ---: | ---: | ---: | ---: |
| **True Positives (`TP`)** | `170` | `154` | **`227`** | `+57` |
| **False Positives (`FP`)** | `30` | `46` | **`0`** | `-30` |
| **False Negatives (`FN`)** | `58` | `74` | **`1`** | `-57` |
| **Micro-Precision** | `0.8500` (`85.00%`) | `0.7700` (`77.00%`) | **`1.0000` (`100.00%`)** | `+15.00 pp` |
| **Micro-Recall** | `0.7456` (`74.56%`) | `0.6754` (`67.54%`) | **`0.9956` (`99.56%`)** | `+25.00 pp` |
| **Micro-F1 (Primary)** | **`0.7944` (`79.44%`)** | `0.7196` (`71.96%`) | **`0.9978` (`99.78%`)** | **`+20.34 pp`** |
| **Macro-F1 (`50` JDs)** | `0.7783` (`77.83%`) | `0.7060` (`70.60%`) | **`0.9978` (`99.78%`)** | `+21.95 pp` |
| **Required-Skill Recall (`178`)** | `0.8427` (`150/178`) | `0.7528` (`134/178`) | **`0.9944` (`177/178`)** | `+15.17 pp` |
| **Optional-Skill Recall (`50`)** | `0.4000` (`20/50`) | `0.4000` (`20/50`) | **`1.0000` (`50/50`)** | `+60.00 pp` |
| **Exact-Set Match (`50` JDs)** | `4 / 50` (`8.00%`) | `2 / 50` (`4.00%`) | **`49 / 50` (`98.00%`)** | `+45 JDs` (`+90.00 pp`) |

---

## 3. Three Baseline Error Patterns (`88 / 88` Primary Errors Accounted For)

1. **Skill Under-Extraction & Optional-Skill Omission (`56 / 88` = `63.64%`; `56` FN):** Dropped `60.0%` (`30 / 50`) of preferred/bonus skills (`73.3%` dropped on `"... is a plus, not a must."`) and stopped early on multi-skill requirement lists (`25` explicit required FNs + `1` implicit duty FN on `JD024`).
2. **Unconstrained Vocabulary & Non-Canonical Drift (`20 / 88` = `22.73%`; `18` FP + `2` FN):** Generated `16` out-of-taxonomy soft skills (`Leadership`, `Teamwork`, `Problem Solving`, `Communication`, `Time Management`) and `2` overly broad truncated labels (`API` for `REST APIs`; `Social Media` for `Social Media Marketing`), plus `16` alias variants (`Excel`, `Financial Modeling`, `Node`, `JS`, `ML`, `Postgres`) that lose `-7.48 pp` F1 unless normalized.
3. **Employer / Industry Context Leakage (`12 / 88` = `13.64%`; `12` FP — `100%` of in-taxonomy FPs):** Hallucinated canonical tech skills onto non-matching roles purely from company names (`Orbit Logistics` → `SAP` [4], `Lumen Cloud Systems` → `Kubernetes` [3], `Kosha Fintech` → `Blockchain` [3], `Nimbus AI Labs` → `Machine Learning` [2]).

---

## 4. Candidate Improvement Summary

Implemented in [`experiments/phase6_candidate/`](../experiments/phase6_candidate/) without touching baseline artifacts:
- Isolates `description` clauses (excluding `company` and opening role headers), classifies clauses into `required` vs. `optional` modality cues, scans exhaustively using longest-span whole-token taxonomy + alias matching, and validates verbatim clause grounding + closed-taxonomy membership (`validate_structured_prediction`).
- Eliminates `87` of `88` baseline errors (`46 / 50` JDs improved, `0` worsened), leaving `1` FN on `JD024` (`Content Writing`, implied by `"You will write guides and product pages."` without naming the skill).

---

## 5. Essential Caveats

1. **In-Sample Development Benchmark:** `JD001`–`JD050` is the same `50`-JD corpus audited in Phases 2–5, **not** an unseen held-out test set.
2. **Deterministic PoC, Not Live LLM Inference:** Because no external LLM API keys exist in the local environment, the candidate is a deterministic NLP proof of concept (with a companion LLM structured-prompt spec in `candidate_config.json`).
3. **Template Favorability:** `227 / 228` gold skills appear verbatim in clean synthetic sentences; real-world unstructured JDs require held-out testing and hybrid LLM + validator disambiguation.

---

## 6. Key Project Links

- **Start Here — One-Page Write-Up:** [`SUBMISSION.md`](../SUBMISSION.md) | [`SUBMISSION.pdf`](../SUBMISSION.pdf)
- **Per-JD Right / Wrong / Missing Labels:** [`results/labels.csv`](../results/labels.csv)
- **Full Submission Report:** [`report/final-evaluation-report.md`](./final-evaluation-report.md)
- **Dataset Audit (Phase 2):** [`analysis/dataset-audit.md`](../analysis/dataset-audit.md) | [`src/audit_datasets.py`](../src/audit_datasets.py)
- **Evaluation Rubric & Alias Map (Phase 3):** [`evaluation/evaluation-rubric.md`](../evaluation/evaluation-rubric.md) | [`evaluation/normalization-map.json`](../evaluation/normalization-map.json)
- **Model-Blind Gold Standard (Phase 4):** [`data/gold-standard-annotations.json`](../data/gold-standard-annotations.json) | [`evaluation/annotation-log.md`](../evaluation/annotation-log.md) | [`src/validate_annotations.py`](../src/validate_annotations.py)
- **Baseline Evaluation & Errors (Phase 5):** [`analysis/evaluation-report.md`](../analysis/evaluation-report.md) | [`results/metrics.json`](../results/metrics.json) | [`results/error_examples.csv`](../results/error_examples.csv) | [`src/evaluate_model.py`](../src/evaluate_model.py)
- **Candidate Experiment (Phase 6):** [`experiments/phase6_candidate/comparison_report.md`](../experiments/phase6_candidate/comparison_report.md) | [`experiments/phase6_candidate/run_candidate_experiment.py`](../experiments/phase6_candidate/run_candidate_experiment.py)
