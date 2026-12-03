# SkillLens — Quick Results Overview (5-Minute Reviewer Guide)

## 1. Project Overview

**SkillLens** evaluates an AI skill-extraction model that tags internship job descriptions for a student job-matching platform. Across **50 job descriptions** (`data/job-descriptions-tagged.csv`) and a **54-skill controlled taxonomy** (`data/skill-list.csv`), we audited the raw data, locked an explicit evaluation rubric and `6`-alias normalization map before scoring, created a **model-blind** ground-truth dataset with verbatim textual evidence (`228` gold skill instances: `178` required, `50` optional), diagnosed all `88` baseline errors, and tested an isolated deterministic **Clause-Grounded Two-Tier Extractor** proof of concept.

---

## 2. Baseline vs. Candidate Summary (`JD001`–`JD050` — Candidate Is an In-Sample Regex Proof of Concept)

> **Important:** The candidate columns (`227/228` TP, `0` FP, `1` FN) are an **in-sample regex proof of concept** run on the same 50 template-derived JDs analyzed in Phase 5—not held-out generalization evidence (out-of-sample performance remains untested until human-authored JDs are supplied in `data/heldout/`). Set-level `TP/FP/FN` (`227/0/1`) and internal tier mismatches (`0 / 227`) match whether `dataset_specific_rules` are **OFF** (primary) or **ON** after general prepositional/conditional `"bonus"` patterns (`Bonus if/for/when/to ...`) resolved the `20 / 227` optional-tier mismatches observed under earlier narrow `"bonus"` rules (body clauses override title skills in all modes).

| Metric | Baseline (Normalized) | Baseline (Strict Raw) | Candidate — General (`OFF`) | Candidate — Dataset Rules (`ON`) | Delta (General − Baseline Norm) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **True Positives (`TP`)** | `170` | `154` | **`227`** | `227` | `+57` |
| **False Positives (`FP`)** | `30` | `46` | **`0`** | `0` | `-30` |
| **False Negatives (`FN`)** | `58` | `74` | **`1`** | `1` | `-57` |
| **Micro-Precision** | `0.8500` (`85.00%`) | `0.7700` (`77.00%`) | **`1.0000` (`100.00%`)** | `1.0000` (`100.00%`) | `+15.00 pp` |
| **Micro-Recall** | `0.7456` (`74.56%`) | `0.6754` (`67.54%`) | **`0.9956` (`99.56%`)** | `0.9956` (`99.56%`) | `+25.00 pp` |
| **Micro-F1 (Primary)** | **`0.7944` (`79.44%`)** | `0.7196` (`71.96%`) | **`0.9978` (`99.78%`)** | `0.9978` (`99.78%`) | **`+20.34 pp`** |
| **Macro-F1 (`50` JDs)** | `0.7783` (`77.83%`) | `0.7060` (`70.60%`) | **`0.9978` (`99.78%`)** | `0.9978` (`99.78%`) | `+21.95 pp` |
| **Required-Skill Recall (`178`)** | `0.8427` (`150/178`) | `0.7528` (`134/178`) | **`0.9944` (`177/178`)** | `0.9944` (`177/178`) | `+15.17 pp` |
| **Optional-Skill Recall (`50`)** | `0.4000` (`20/50`) | `0.4000` (`20/50`) | **`1.0000` (`50/50`)** | `1.0000` (`50/50`) | `+60.00 pp` |
| **Exact-Set Match (`50` JDs)** | `4 / 50` (`8.00%`) | `2 / 50` (`4.00%`) | **`49 / 50` (`98.00%`)** | `49 / 50` (`98.00%`) | `+45 JDs` (`+90.00 pp`) |
| **Tier Mismatches Among TPs** | — | — | `0 / 227` | `0 / 227` | — |

---

## 3. Three Baseline Error Patterns (`88 / 88` Primary Errors Accounted For)

1. **Skill Under-Extraction & Optional-Skill Omission (`56 / 88` = `63.64%`; `56` FN):** Dropped `60.0%` (`30 / 50`) of preferred/bonus skills (`73.3%` dropped on `"... is a plus, not a must."`) and omitted `25` explicit required skills in multi-skill clauses (`+1` implicit duty FN on `JD024`).
2. **Unconstrained Vocabulary & Non-Canonical Drift (`20 / 88` = `22.73%`; `18` FP + `2` FN):** Generated `16` out-of-taxonomy soft skills (`Leadership`, `Teamwork`, `Problem Solving`, `Communication`, `Time Management`) and `2` overly broad truncated labels (`API` for `REST APIs`; `Social Media` for `Social Media Marketing`), plus `16` alias variants (`Excel`, `Financial Modeling`, `Node`, `JS`, `ML`, `Postgres`) that lose `-7.48 pp` F1 unless normalized.
3. **Candidate Employer / Industry Context Leakage (`12 / 88` = `13.64%`; `12` FP — `100%` of in-taxonomy FPs):** Unsupported canonical tech skills cluster by company name (`Orbit Logistics` → `SAP` [4], `Lumen Cloud Systems` → `Kubernetes` [3], `Kosha Fintech` → `Blockchain` [3], `Nimbus AI Labs` → `Machine Learning` [2]), consistent with company-name leakage; the baseline model was not re-run with the company hidden, so causation is unproven (see `results/leakage_check.csv`).

---

## 4. Candidate Improvement Summary

Implemented in [`experiments/phase6_candidate/`](../experiments/phase6_candidate/) without touching baseline artifacts:
- Extracts skills from `title` and `description` clauses (`company` excluded), strips opening announcement scaffolding while preserving title skills, classifies `required` vs. `optional` cues via word-boundary regexes, guards ambiguous short tokens (`Excel`, `R`, `ML`, `JS`, `Node`, `Git`), and validates verbatim grounding + closed-taxonomy membership (`validate_structured_prediction`).
- Reduces in-sample benchmark errors from `88` to `1` (`46 / 50` JDs improved, `0` worsened), leaving `1` FN on `JD024` (`Content Writing`, implied by `"You will write guides and product pages."` without naming the skill).

---

## 5. Known Limitations

1. **In-Sample, Template-Derived Benchmark:** `JD001`–`JD050` is the same `50`-JD template-derived corpus audited in Phases 2–5 (`227 / 228` gold skills appear verbatim in structured clauses), **not** an unseen held-out test set.
2. **Regex Proof of Concept (Not an LLM):** Because no external LLM API keys exist in the local environment, the candidate is a deterministic regex/rule proof of concept (with a companion LLM prompt spec in `candidate_config.json`), not live LLM inference.
3. **Causal Explanations Are Hypotheses:** Mechanistic explanations for the baseline's errors (such as list truncation or employer-name leakage) are hypotheses consistent with observed outputs rather than proven causal ablations.

---

## 6. Key Project Links

- **Start Here — One-Page Write-Up:** [`SUBMISSION.md`](../SUBMISSION.md) | [`SUBMISSION.pdf`](../SUBMISSION.pdf)
- **Per-JD Right / Wrong / Missing Labels:** [`results/labels.csv`](../results/labels.csv)
- **Full Submission Report:** [`docs/final-evaluation-report.md`](./final-evaluation-report.md)
- **Dataset Audit (Phase 2):** [`docs/dataset-audit.md`](./dataset-audit.md) | [`src/audit_datasets.py`](../src/audit_datasets.py)
- **Evaluation Rubric & Alias Map (Phase 3):** [`evaluation/evaluation-rubric.md`](../evaluation/evaluation-rubric.md) | [`evaluation/normalization-map.json`](../evaluation/normalization-map.json)
- **Model-Blind Gold Standard (Phase 4):** [`data/gold-standard-annotations.json`](../data/gold-standard-annotations.json) | [`evaluation/annotation-log.md`](../evaluation/annotation-log.md) | [`src/validate_annotations.py`](../src/validate_annotations.py)
- **Baseline Evaluation & Errors (Phase 5):** [`docs/evaluation-report.md`](./evaluation-report.md) | [`results/metrics.json`](../results/metrics.json) | [`results/error_examples.csv`](../results/error_examples.csv) | [`src/evaluate_model.py`](../src/evaluate_model.py)
- **Candidate Experiment (Phase 6):** [`docs/comparison_report.md`](./comparison_report.md) | [`experiments/phase6_candidate/run_candidate_experiment.py`](../experiments/phase6_candidate/run_candidate_experiment.py)
