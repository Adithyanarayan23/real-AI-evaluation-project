# SkillLens — Evaluating the Reliability of AI-Generated Job Skill Tags

> **Note:** This is the detailed README. The short entry-point README is at the repository root. Narrative reports formerly in `report/`, `analysis/`, and `experiments/phase6_candidate/*.md` now live in `docs/`. Because [`evaluation/evaluation-rubric.md`](../evaluation/evaluation-rubric.md) is SHA-256 hash-locked, its internal link to `../analysis/dataset-audit.md` predates the move to `docs/` and is intentionally left untouched (the target file is now at [`docs/dataset-audit.md`](./dataset-audit.md)).

**SkillLens** is a reproducible, end-to-end AI evaluation study examining how reliably an AI skill-tagging model extracts canonical skills from internship job descriptions for a student job-matching platform.

> **Start Here — Primary Submission Entry Points:**
> - **One-Page Submission Write-Up:** [`SUBMISSION.md`](../SUBMISSION.md) | [`SUBMISSION.pdf`](../SUBMISSION.pdf)
> - **Per-JD Right / Wrong / Missing Labels:** [`results/labels.csv`](../results/labels.csv)
> - **Supporting Material:** [`report/results-overview.md`](./results-overview.md) (5-minute overview) | [`report/final-evaluation-report.md`](./final-evaluation-report.md) (full technical report)

---

## 1. Problem Statement & Objectives

A student job-matching platform uses AI-generated skill tags to connect students with internship opportunities:
- **False Positives (unsupported or invalid tags)** route students toward unsuitable roles and erode trust in platform recommendations.
- **False Negatives (missed tags)** hide relevant opportunities from qualified students whose profiles match the actual job requirements.
- **Non-canonical formatting** (abbreviations, alternate spellings, or out-of-taxonomy soft skills) breaks deterministic profile-to-job matching even when the underlying concept is reasonable.

### Project Objectives
1. **Audit** the raw job-description and skill-taxonomy datasets in strictly read-only mode ([`analysis/dataset-audit.md`](./dataset-audit.md)).
2. **Define** a locked evaluation rubric and 1:1 synonym normalization policy *before* labeling or scoring ([`evaluation/evaluation-rubric.md`](../evaluation/evaluation-rubric.md), [`evaluation/normalization-map.json`](../evaluation/normalization-map.json)).
3. **Construct** an auditable, **model-blind** gold-standard benchmark across all 50 job descriptions with verbatim textual evidence ([`data/gold-standard-annotations.json`](../data/gold-standard-annotations.json)).
4. **Quantify** baseline reliability across primary normalized and strict raw-string views and diagnose root-cause failure patterns ([`analysis/evaluation-report.md`](./evaluation-report.md), [`results/metrics.json`](../results/metrics.json)).
5. **Prototype & Benchmark** one isolated candidate improvement addressing the largest failure pattern without altering baseline artifacts ([`experiments/phase6_candidate/`](../experiments/phase6_candidate/)).

---

## 2. Dataset & Evaluation Methodology

### Source Inputs (Read-Only, SHA-256 Verified)
| File | Contents | Key Audit Facts |
| :--- | :--- | :--- |
| [`data/job-descriptions-tagged.csv`](../data/job-descriptions-tagged.csv) | `50` internship JDs (`JD001`–`JD050`), `5` columns (`jd_id`, `title`, `company`, `description`, `model_tags`) | `10` role titles (`5` JDs each), `10` companies, `40–52` words/JD, `200` total predicted tag instances (`61` unique strings; `1–7` tags/JD, mean `4.00`). |
| [`data/skill-list.csv`](../data/skill-list.csv) | `54` allowed canonical skills (`AWS` through `Zendesk`) | `0` duplicates/blanks; `48` predicted strings match exactly (`166/200 = 83.0%`), `13` (`34/200 = 17.0%`) are non-exact aliases or out-of-list terms. |

### Key Methodology Rules
- **Closed-World Taxonomy:** Every gold-standard skill must belong to `data/skill-list.csv` (`54` skills). Unmappable model predictions count as False Positives; out-of-taxonomy prose (`"Good communication matters in this team."` in `50/50` JDs) is excluded at the Source Gate and never penalizes the model.
- **Model-Blind Ground Truth (`228` Gold Skill Instances):** Annotated from `jd_id`, `title`, and `description` with `model_tags` completely hidden (`178` `required`, `50` `optional` across `45` unique skills; `227` `explicit` + `1` `functional_entailment` on `JD024`). Both `required` and explicitly stated `optional` (`Bonus`, `Nice to have`, `is a plus, not a must`) skills are included in primary ground truth $G_i = G_i^{\text{req}} \cup G_i^{\text{opt}}$, with separate tier recall tracked diagnostically.
- **Locked 6-Alias Normalization Map:** Credits true 1:1 equivalents (`Excel` → `Microsoft Excel`, `Financial Modeling` → `Financial Modelling`, `Node` → `Node.js`, `Postgres` → `PostgreSQL`, `JS` → `JavaScript`, `ML` → `Machine Learning`), while keeping overly broad truncations (`API` ≠ `REST APIs`; `Social Media` ≠ `Social Media Marketing`) and distinct sibling skills separate.
- **Metrics:** Corpus **Micro-Averaged Precision, Recall, and F1** (primary), supplemented by per-JD Macro averages, Exact-Set Match accuracy, Required vs. Optional Recall, and Strict Raw-String conformance (True Negatives excluded).

---

## 3. Baseline Results, Error Analysis & Candidate Comparison

### Baseline vs. Candidate Metrics (`JD001`–`JD050` — Candidate Is an In-Sample Proof of Concept)

> **Important:** The candidate columns (`227/228` TP, `0` FP, `1` FN) are an **in-sample regex proof of concept** evaluated on the same 50 template-derived JDs used for error analysis—not held-out generalization evidence; out-of-sample performance remains untested until human-created examples are added to `data/heldout/`. Primary candidate metrics run with `dataset_specific_rules` **OFF**; set-level `TP/FP/FN` (`227/0/1`, `Micro-F1 = 0.9978`) and internal tier mismatches (`0 / 227`) now match between **OFF** and **ON** after general conditional/prepositional `"bonus"` patterns (`Bonus if/for/when/to ...`) resolved the `20 / 227` optional-tier mismatches seen under earlier narrow `"bonus"` rules (template-specific strings like `"Bonus if you have used"` remain isolated inside `dataset_specific_rules`, and body clauses override title skills in both modes).

| Metric | Baseline (Normalized) | Baseline (Strict Raw) | Candidate — General Rules (`OFF`) | Candidate — Dataset Rules (`ON`) | Delta (General − Baseline Norm) |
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

### Three Baseline Error Patterns (`88 / 88` Primary Errors)
1. **Pattern 1 — Skill Under-Extraction & Optional-Skill Omission (`56 / 88` = `63.64%`; `56` FN):** Dropped `60.0%` (`30 / 50`) of optional skills (`73.3%` dropped when phrased as `"... is a plus, not a must."`, e.g., `JD001`, `JD010`) and omitted `25` explicit required skills in multi-skill clauses (e.g., `JD010`, `JD043`) plus `1` implicit duty FN (`JD024`).
2. **Pattern 2 — Unconstrained Vocabulary & Non-Canonical Drift (`20 / 88` = `22.73%`; `18` FP + `2` FN):** Emitted `16` out-of-taxonomy soft skills (`Leadership` [7], `Teamwork` [3], `Problem Solving` [3], `Communication` [2], `Time Management` [1]) and `2` truncated broad tags (`API` on `JD023`, `Social Media` on `JD045`), plus `16` raw alias variants costing `-7.48 pp` F1 without normalization.
3. **Pattern 3 — Candidate Employer / Industry Context Leakage (`12 / 88` = `13.64%`; `12` FP — `100%` of in-taxonomy FPs):** Unsupported canonical tech skills cluster by company name (`Orbit Logistics` → `SAP` [`4` JDs], `Lumen Cloud Systems` → `Kubernetes` [`3` JDs], `Kosha Fintech` → `Blockchain` [`3` JDs], `Nimbus AI Labs` → `Machine Learning` [`2` JDs]), consistent with employer-name leakage; the baseline model was not re-run with the company hidden, so causation is unproven.

### Phase 6 Candidate Experiment (Deterministic Regex Proof of Concept)
Implemented in [`experiments/phase6_candidate/`](../experiments/phase6_candidate/), the candidate extracts skills from `title` and `description` clauses (`company` excluded), strips opening announcement scaffolding while preserving title skills, classifies `required` vs. `optional` cues with word-boundary regexes, applies context guards on ambiguous short tokens (`Excel`, `R`, `ML`, `JS`, `Node`, `Git`), and enforces schema validation (`validate_structured_prediction`). On the in-sample 50-JD benchmark, errors fall from `88` to `1` (`JD024` `Content Writing`, an implicit functional entailment).

---

## 4. Known Limitations

1. **In-Sample, Template-Derived Benchmark (No Held-Out Test Set):** `JD001`–`JD050` is the same 50-JD template-derived dataset audited in Phases 2–5 (`227 / 228` gold skills appear verbatim in structured sentences). Candidate scores measure *in-sample regression recovery*, **not** out-of-sample generalization.
2. **Regex Proof of Concept (Not an LLM):** Because no external LLM API keys or baseline model endpoints exist in this offline workspace, the Phase 6 candidate is a deterministic regex/rule proof of concept (with a reference LLM prompt spec in [`candidate_config.json`](../experiments/phase6_candidate/candidate_config.json)), so it misses paraphrased semantic entailments (`JD024`).
3. **Causal Explanations for Baseline Errors Are Hypotheses:** Mechanistic explanations for the baseline's errors (e.g., single-pass list truncation, company-name leakage) are hypotheses consistent with observed outputs; confirming them causally would require controlled ablations on the original model.
4. **Corpus Size, Single Annotator & Unused Taxonomy Slice:** `50` concise JDs leave `9 / 54` approved skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) with zero positive ground-truth support, and gold labels come from a single model-blind annotator.

---

## 5. Repository Structure

```text
SkillLens/
├── SUBMISSION.md                                    # Start here: one-page evaluation write-up (<=450 words)
├── SUBMISSION.pdf                                   # One-page A4 PDF export of SUBMISSION.md
├── README.md                                        # Project entry point, summary metrics, and reproduction guide
├── .gitignore                                       # Lightweight Python ignore rules
├── .gitattributes                                   # Preserves data/* line endings across Git checkouts
├── data/                                            # Read-only source CSVs & Phase 4 ground-truth annotations
│   ├── README.md
│   ├── job-descriptions-tagged.csv                  # Immutable source: 50 JDs + baseline model_tags
│   ├── skill-list.csv                               # Immutable source: 54 allowed canonical skills
│   ├── gold-standard-annotations.json               # Model-blind ground truth (tiers, verbatim quotes, basis, notes)
│   ├── gold-standard-annotations.csv                # Tabular 50-row ground-truth summary
│   └── heldout/                                     # Header-only templates for human-authored out-of-sample JDs
├── evaluation/                                      # Evaluation methodology, normalization map, and annotation log
│   ├── README.md
│   ├── evaluation-rubric.md                         # Locked Phase 3 TP/FP/FN, tier, ambiguity, and metric rules
│   ├── normalization-map.json                       # Locked 6-entry canonical alias table & non-equivalences
│   └── annotation-log.md                            # Phase 4 model-blind annotation process & adjudications
├── src/                                             # Deterministic Python 3.10+ standard-library pipeline package
│   ├── __init__.py
│   ├── README.md
│   ├── integrity.py                                 # Shared LF-normalized SHA-256 & manifest helpers
│   ├── reports.py                                   # Markdown report builders (baseline & candidate)
│   ├── audit_datasets.py                            # Phase 2 read-only dataset & vocabulary audit
│   ├── validate_annotations.py                      # Phase 4 read-only, model-blind annotation validator
│   ├── evaluate_model.py                            # Phase 5 baseline metric scorer & 3-pattern error analyzer
│   ├── make_rater_sheet.py                          # Blank 10-JD second-rater sheet generator
│   ├── agreement.py                                 # Inter-rater agreement & Cohen's kappa scorer
│   └── templates/                                   # Markdown report templates populated from computed data
├── results/                                         # Machine-readable baseline metrics, manifest, and label tables
│   ├── README.md
│   ├── manifest.json                                # Regenerated SHA-256 manifest of generated output files
│   ├── audit_summary.json                           # JSON output from src/audit_datasets.py
│   ├── metrics.json                                 # Baseline normalized & strict metrics + input SHA-256 hashes
│   ├── required_only_metrics.json                   # Additive required-only scoring view
│   ├── leakage_check.csv                            # Per-(skill, company) unsupported prediction counts
│   ├── rater2-blank.csv                             # Blank 10-JD sheet for an independent second rater
│   ├── labels.csv                                   # Per-JD right, wrong (P2/P3), and missing skill labels
│   ├── per_jd_metrics.csv                           # Per-JD baseline scores across JD001–JD050
│   ├── error_examples.csv                           # All 88 baseline errors categorized by pattern & subtype
│   └── error_analysis.md                            # Focused 3-pattern error breakdown & proposal
├── experiments/                                     # Isolated candidate experiments (baseline untouched)
│   └── phase6_candidate/
│       ├── README.md
│       ├── candidate_config.json                    # General modality rules, dataset_specific_rules & LLM prompt spec
│       ├── run_candidate_experiment.py              # Clause-grounded two-tier extractor, validator & comparator
│       ├── run_heldout.py                           # Held-out evaluation harness (refuses empty templates)
│       ├── test_extractor.py                        # Stress tests for edge cases, context guards, and negations
│       ├── candidate_predictions.json               # Validated two-tier predictions + verbatim evidence clauses
│       ├── candidate_metrics.json                   # Candidate metrics (general & dataset-specific) + deltas
│       ├── candidate_tier_metrics.json              # Tier-level recall & mismatch breakdown (OFF vs. ON)
│       └── candidate_per_jd_metrics.csv             # Side-by-side per-JD baseline vs. candidate comparison
└── docs/                                            # Narrative audit, baseline, candidate, and guide documents
    ├── full-readme.md                               # Detailed project documentation (this file)
    ├── dataset-audit.md                             # Phase 2 dataset audit report
    ├── evaluation-report.md                         # Phase 5 baseline metrics, error analysis & improvement proposal
    ├── comparison_report.md                         # Phase 6 candidate comparison, trade-offs & limitations
    ├── results-overview.md                          # Concise 5-minute reviewer overview
    ├── final-evaluation-report.md                   # Complete technical report covering Phases 1–6
    ├── heldout-guide.md                             # Instructions for creating & scoring unseen held-out JDs
    └── rater-guide.md                               # Instructions for independent second-rater agreement
```

---

## 6. Reproducing All Results

**Requirements:** Python **3.10+** (uses **only the Python standard library** — `argparse`, `collections`, `csv`, `difflib`, `hashlib`, `io`, `json`, `pathlib`, `re`, `statistics`, `sys`; zero external `pip` packages or API keys required).

Run the complete read-only verification and evaluation suite from the repository root:

```bash
# 1. Re-run the Phase 2 read-only dataset & vocabulary audit
python -m src.audit_datasets

# 2. Validate Phase 4 model-blind ground-truth annotations & source SHA-256 hashes
python -m src.validate_annotations

# 3. Recompute Phase 5 baseline metrics & 3-pattern error analysis
python -m src.evaluate_model

# 4. Run the isolated Phase 6 Clause-Grounded Two-Tier candidate experiment
python -m experiments.phase6_candidate.run_candidate_experiment

# 5. Run candidate extractor stress tests (edge cases, short-token guards, negations)
python -m experiments.phase6_candidate.test_extractor

# 6. Score human-labeled held-out JDs once data/heldout/ is filled
python -m experiments.phase6_candidate.run_heldout
```

Every script verifies line-ending-normalized SHA-256 checksums (`\r\n` normalized to `\n`) of locked input files in `data/` and `evaluation/`, tracks generated output digests in [`results/manifest.json`](../results/manifest.json), exits non-zero on any integrity failure, and produces deterministic outputs across CRLF and LF checkouts.
