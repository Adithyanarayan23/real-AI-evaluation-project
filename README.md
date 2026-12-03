# SkillLens — AI Job Skill Tag Evaluation

SkillLens is a reproducible evaluation framework assessing how reliably an AI skill-tagging model extracts canonical skills from internship job descriptions for a student job-matching platform.

**Start here:** [`SUBMISSION.pdf`](./SUBMISSION.pdf) | [`SUBMISSION.md`](./SUBMISSION.md) | [`results/labels.csv`](./results/labels.csv) | [Detailed Documentation (`docs/full-readme.md`)](./docs/full-readme.md)

## 1. Problem Statement
Student job-matching platforms rely on extracted skill tags to connect candidates with internships:
- **False positives** (unsupported or out-of-taxonomy tags) route students to unsuitable roles.
- **False negatives** (missed required or optional skills) hide relevant roles from qualified students.
- **Surface drift** (abbreviations, US/UK spelling variants, or truncated labels) breaks exact profile-to-job matching.

## 2. Dataset Description
- **[`data/job-descriptions-tagged.csv`](./data/job-descriptions-tagged.csv):** `50` fictional internship job descriptions (`JD001`–`JD050`, `40–52` words each across `10` roles and `10` companies) with `200` pre-computed baseline `model_tags` (`61` unique strings).
- **[`data/skill-list.csv`](./data/skill-list.csv):** Closed taxonomy of `54` allowed canonical skills (`AWS` through `Zendesk`).
- **[`data/gold-standard-annotations.json`](./data/gold-standard-annotations.json):** `228` manually created, model-blind gold skill annotations (`178` `required`, `50` `optional` across `45` unique taxonomy skills; `227` `explicit` + `1` `functional_entailment` on `JD024`), each linked to a verbatim `evidence_span`.

## 3. Evaluation Methodology
Defined in [`evaluation/evaluation-rubric.md`](./evaluation/evaluation-rubric.md) and [`evaluation/normalization-map.json`](./evaluation/normalization-map.json) before scoring:
- **Closed-world taxonomy:** Gold labels must belong to the `54` canonical skills. Unmappable model tags count as `FP`; out-of-taxonomy prose (`"Good communication matters in this team."`) is never penalized as `FN`.
- **1:1 alias normalization:** Credits `6` case-insensitive aliases (`Excel` → `Microsoft Excel`, `Financial Modeling` → `Financial Modelling`, `Node` → `Node.js`, `Postgres` → `PostgreSQL`, `JS` → `JavaScript`, `ML` → `Machine Learning`), while keeping broad truncations (`API` ≠ `REST APIs`, `Social Media` ≠ `Social Media Marketing`) distinct.
- **Evaluation views:** Primary corpus micro-averaged Precision/Recall/F1 over required + explicit optional skills (`results/metrics.json`), alongside an additive required-only view (`results/required_only_metrics.json`) and strict raw-string view.

## 4. Baseline Evaluation (`JD001`–`JD050`)
| View | `TP` | `FP` | `FN` | Micro-Precision | Micro-Recall | Micro-F1 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Primary (Normalized)** | `170` | `30` | `58` | `0.8500` | `0.7456` | **`0.7944`** |
| **Required-Only View** | `150` | `30` | `28` | `0.8333` | `0.8427` | `0.8380` |
| **Strict Raw-String** | `154` | `46` | `74` | `0.7700` | `0.6754` | `0.7196` |

All `88` primary errors (`30` `FP` + `58` `FN`; [`results/error_examples.csv`](./results/error_examples.csv)) group into three patterns:
1. **P1 — Under-extraction (`56/88`, `56` FN):** Drops `30/50` optional skills (`40.0%` optional recall vs. `84.3%` required recall) and `26` required skills in multi-skill clauses.
2. **P2 — Out-of-list vocabulary & aliases (`20/88`, `18` FP + `2` FN):** Emits `16` non-taxonomy soft skills (`Leadership`, `Teamwork`, etc.), `2` truncated tags (`API`, `Social Media`), plus `16` raw alias instances.
3. **P3 — Employer-name leakage (`12/88`, `12` FP):** Unsupported taxonomy skills (`SAP`, `Kubernetes`, `Blockchain`, `Machine Learning`) cluster exclusively on single employers ([`results/leakage_check.csv`](./results/leakage_check.csv)), consistent with company-name inference (causation unproven without company-field ablation).

## 5. Candidate Extractor Proof of Concept (`experiments/phase6_candidate/`)
[`run_candidate_experiment.py`](./experiments/phase6_candidate/run_candidate_experiment.py) implements an offline deterministic **clause-grounded two-tier regex extractor** (not an LLM):
- Excludes `company` to prevent employer leakage, segments sentences/sub-clauses, classifies `required` vs. `optional` modality cues (with span-level negation scopes, coordinated list tier propagation, and body-over-title tier precedence), matches the `54`-skill taxonomy longest-span-first with short-token guards, and enforces verbatim substring + schema validation (`validate_structured_prediction`).
- **In-sample 50-JD result:** `TP=227, FP=0, FN=1` (`Micro-F1=0.9978`, `0/227` tier mismatches in both general `OFF` and dataset-specific `ON` modes; misses `1` paraphrased entailment `Content Writing` on `JD024`). See [`docs/comparison_report.md`](./docs/comparison_report.md).

## 6. Installation & Reproduction
Requires **Python 3.10+** using **only the Python standard library** (zero third-party packages or API keys).

```bash
# Run from the repository root
python -m src.audit_datasets
python -m src.validate_annotations
python -m src.evaluate_model
python -m experiments.phase6_candidate.run_candidate_experiment
python -m experiments.phase6_candidate.test_extractor
python -m experiments.phase6_candidate.run_heldout   # refuses until data/heldout/ is manually populated
```
Every script verifies line-ending-normalized SHA-256 checksums of locked inputs before and after execution.

## 7. Known Limitations
- **In-sample, template-derived benchmark:** `JD001`–`JD050` is the same `50`-JD development set used for error diagnosis; [`data/heldout/`](./data/heldout/) contains header-only templates, so out-of-sample generalization remains **untested**.
- **Deterministic regex PoC (not an LLM):** Matches explicit taxonomy terms and aliases rather than inferring paraphrased duties (`JD024`).
- **Single annotator:** Gold labels come from one model-blind annotator ([`results/rater2-blank.csv`](./results/rater2-blank.csv) is provided for an independent second-rater check via `python -m src.agreement`).
- **Unproven baseline causation:** Baseline failure explanations (e.g., company-name leakage) are observational hypotheses rather than model ablations.

## 8. Project Structure
- `SUBMISSION.md` / `SUBMISSION.pdf`: One-page (`<=450`-word) evaluation summary
- `data/`: Locked source CSVs, model-blind gold annotations, and empty `heldout/` templates
- `evaluation/`: Locked evaluation rubric, `6`-alias normalization map, and annotation log
- `src/`: Audit, validation, baseline evaluation, report-rendering, and second-rater modules
- `results/`: Deterministic JSON/CSV metrics, per-JD labels (`labels.csv`), error logs, and SHA-256 manifest
- `experiments/phase6_candidate/`: Clause-grounded two-tier candidate PoC, `19` stress tests, and held-out runner
- `docs/`: Full audit, baseline evaluation, candidate comparison, and held-out/rater guides
