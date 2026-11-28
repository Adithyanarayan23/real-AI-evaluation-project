# SkillLens — Evaluating the Reliability of AI-Generated Job Skill Tags

**SkillLens** is a reproducible, end-to-end AI evaluation study examining how reliably an AI skill-tagging model extracts canonical skills from internship job descriptions for a student job-matching platform.

> **Start Here — Primary Submission Entry Points:**
> - **One-Page Submission Write-Up:** [`SUBMISSION.md`](./SUBMISSION.md) | [`SUBMISSION.pdf`](./SUBMISSION.pdf)
> - **Per-JD Right / Wrong / Missing Labels:** [`results/labels.csv`](./results/labels.csv)
> - **Supporting Material:** [`report/results-overview.md`](./report/results-overview.md) (5-minute overview) | [`report/final-evaluation-report.md`](./report/final-evaluation-report.md) (full technical report)

---

## 1. Problem Statement & Objectives

A student job-matching platform uses AI-generated skill tags to connect students with internship opportunities:
- **False Positives (unsupported or invalid tags)** route students toward unsuitable roles and erode trust in platform recommendations.
- **False Negatives (missed tags)** hide relevant opportunities from qualified students whose profiles match the actual job requirements.
- **Non-canonical formatting** (abbreviations, alternate spellings, or out-of-taxonomy soft skills) breaks deterministic profile-to-job matching even when the underlying concept is reasonable.

### Project Objectives
1. **Audit** the raw job-description and skill-taxonomy datasets in strictly read-only mode ([`analysis/dataset-audit.md`](./analysis/dataset-audit.md)).
2. **Define** a locked evaluation rubric and 1:1 synonym normalization policy *before* labeling or scoring ([`evaluation/evaluation-rubric.md`](./evaluation/evaluation-rubric.md), [`evaluation/normalization-map.json`](./evaluation/normalization-map.json)).
3. **Construct** an auditable, **model-blind** gold-standard benchmark across all 50 job descriptions with verbatim textual evidence ([`data/gold-standard-annotations.json`](./data/gold-standard-annotations.json)).
4. **Quantify** baseline reliability across primary normalized and strict raw-string views and diagnose root-cause failure patterns ([`analysis/evaluation-report.md`](./analysis/evaluation-report.md), [`results/metrics.json`](./results/metrics.json)).
5. **Prototype & Benchmark** one isolated candidate improvement addressing the largest failure pattern without altering baseline artifacts ([`experiments/phase6_candidate/`](./experiments/phase6_candidate/)).

---

## 2. Dataset & Evaluation Methodology

### Source Inputs (Read-Only, SHA-256 Verified)
| File | Contents | Key Audit Facts |
| :--- | :--- | :--- |
| [`data/job-descriptions-tagged.csv`](./data/job-descriptions-tagged.csv) | `50` internship JDs (`JD001`–`JD050`), `5` columns (`jd_id`, `title`, `company`, `description`, `model_tags`) | `10` role titles (`5` JDs each), `10` companies, `40–52` words/JD, `200` total predicted tag instances (`61` unique strings; `1–7` tags/JD, mean `4.00`). |
| [`data/skill-list.csv`](./data/skill-list.csv) | `54` allowed canonical skills (`AWS` through `Zendesk`) | `0` duplicates/blanks; `48` predicted strings match exactly (`166/200 = 83.0%`), `13` (`34/200 = 17.0%`) are non-exact aliases or out-of-list terms. |

### Key Methodology Rules
- **Closed-World Taxonomy:** Every gold-standard skill must belong to `data/skill-list.csv` (`54` skills). Unmappable model predictions count as False Positives; out-of-taxonomy prose (`"Good communication matters in this team."` in `50/50` JDs) is excluded at the Source Gate and never penalizes the model.
- **Model-Blind Ground Truth (`228` Gold Skill Instances):** Annotated from `jd_id`, `title`, and `description` with `model_tags` completely hidden (`178` `required`, `50` `optional` across `45` unique skills; `227` `explicit` + `1` `functional_entailment` on `JD024`). Both `required` and explicitly stated `optional` (`Bonus`, `Nice to have`, `is a plus, not a must`) skills are included in primary ground truth $G_i = G_i^{\text{req}} \cup G_i^{\text{opt}}$, with separate tier recall tracked diagnostically.
- **Locked 6-Alias Normalization Map:** Credits true 1:1 equivalents (`Excel` → `Microsoft Excel`, `Financial Modeling` → `Financial Modelling`, `Node` → `Node.js`, `Postgres` → `PostgreSQL`, `JS` → `JavaScript`, `ML` → `Machine Learning`), while keeping overly broad truncations (`API` ≠ `REST APIs`; `Social Media` ≠ `Social Media Marketing`) and distinct sibling skills separate.
- **Metrics:** Corpus **Micro-Averaged Precision, Recall, and F1** (primary), supplemented by per-JD Macro averages, Exact-Set Match accuracy, Required vs. Optional Recall, and Strict Raw-String conformance (True Negatives excluded).

---

## 3. Baseline Results, Error Analysis & Candidate Comparison

### Baseline vs. Candidate Metrics (`JD001`–`JD050` — Candidate Is an In-Sample Proof of Concept)

> **Important:** The candidate column (`227/228` TP, `0` FP, `1` FN) is an **in-sample proof of concept** evaluated on the same 50 JDs used for error analysis—not held-out generalization evidence.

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

### Three Baseline Error Patterns (`88 / 88` Primary Errors)
1. **Pattern 1 — Skill Under-Extraction & Optional-Skill Omission (`56 / 88` = `63.64%`; `56` FN):** Dropped `60.0%` (`30 / 50`) of optional skills (`73.3%` dropped when phrased as `"... is a plus, not a must."`, e.g., `JD001`, `JD010`) and truncated 3–5 skill required lists (`25` explicit required FNs, e.g., `JD010`, `JD043`, plus `1` implicit duty FN on `JD024`).
2. **Pattern 2 — Unconstrained Vocabulary & Non-Canonical Drift (`20 / 88` = `22.73%`; `18` FP + `2` FN):** Emitted `16` out-of-taxonomy soft skills (`Leadership` [7], `Teamwork` [3], `Problem Solving` [3], `Communication` [2], `Time Management` [1]) and `2` truncated broad tags (`API` on `JD023`, `Social Media` on `JD045`), plus `16` raw alias variants costing `-7.48 pp` F1 without normalization.
3. **Pattern 3 — Employer / Industry Context Leakage (`12 / 88` = `13.64%`; `12` FP — `100%` of in-taxonomy FPs):** Hallucinated canonical tech skills onto unrelated roles solely from employer names: `Orbit Logistics` → `SAP` (`4` JDs), `Lumen Cloud Systems` → `Kubernetes` (`3` JDs), `Kosha Fintech` → `Blockchain` (`3` JDs), and `Nimbus AI Labs` → `Machine Learning` (`2` JDs).

### Phase 6 Candidate Experiment (Deterministic Proof of Concept)
Implemented in [`experiments/phase6_candidate/`](./experiments/phase6_candidate/), the candidate isolates `description` clauses (excluding `company` and role-announcement headers), classifies `required` vs. `optional` clause cues, scans exhaustively using longest-span whole-token taxonomy + alias matching, and enforces strict output validation (`validate_structured_prediction`). It reduces benchmark errors from `88` to `1` (`JD024` `Content Writing`, an implicit functional entailment from `"You will write guides and product pages."`).

---

## 4. Honest Limitations

1. **In-Sample Development Benchmark (No Held-Out Test Set):** `JD001`–`JD050` is the same 50-JD dataset audited in Phases 2–5. Candidate scores measure *in-sample regression recovery*, **not** out-of-sample generalization.
2. **Deterministic PoC vs. Live LLM Inference:** Because no external LLM API keys or baseline model endpoints exist in this offline workspace, the Phase 6 candidate is a deterministic NLP proof of concept (with a companion LLM structured-prompt specification in [`candidate_config.json`](./experiments/phase6_candidate/candidate_config.json)).
3. **Synthetic Lexical Favorability:** `227 / 228` (`99.56%`) of gold skills in `job-descriptions-tagged.csv` appear verbatim in structured template sentences. On messy real-world postings with paraphrased duties (like `JD024`) and ambiguous short tokens (`R`, `Git`, `Research`), a purely lexical matcher will miss implicit skills and requires hybrid LLM + validator disambiguation.
4. **Corpus Size & Unused Taxonomy Slice:** `50` concise JDs leave `9 / 54` approved skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) with zero positive ground-truth support, and annotations reflect a single model-blind annotator rather than multi-rater `κ`.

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
│   └── gold-standard-annotations.csv                # Tabular 50-row ground-truth summary
├── evaluation/                                      # Evaluation methodology, normalization map, and annotation log
│   ├── README.md
│   ├── evaluation-rubric.md                         # Locked Phase 3 TP/FP/FN, tier, ambiguity, and metric rules
│   ├── normalization-map.json                       # Locked 6-entry canonical alias table & non-equivalences
│   └── annotation-log.md                            # Phase 4 model-blind annotation process & adjudications
├── src/                                             # Deterministic Python 3.10+ standard-library pipeline scripts
│   ├── README.md
│   ├── integrity.py                                 # Shared line-ending-normalized SHA-256 integrity helper
│   ├── audit_datasets.py                            # Phase 2 read-only dataset & vocabulary audit
│   ├── validate_annotations.py                      # Phase 4 read-only, model-blind annotation validator
│   └── evaluate_model.py                            # Phase 5 baseline metric scorer & 3-pattern error analyzer
├── analysis/                                        # Detailed audit and baseline evaluation reports
│   ├── README.md
│   ├── dataset-audit.md                             # Phase 2 dataset audit report
│   └── evaluation-report.md                         # Phase 5 baseline metrics, error analysis & improvement proposal
├── results/                                         # Machine-readable baseline metrics and discrepancy tables
│   ├── README.md
│   ├── audit_summary.json                           # JSON output from src/audit_datasets.py
│   ├── metrics.json                                 # Baseline normalized & strict metrics + SHA-256 fingerprints
│   ├── labels.csv                                   # Per-JD right, wrong (P2/P3), and missing skill labels
│   ├── per_jd_metrics.csv                           # Per-JD baseline scores across JD001–JD050
│   ├── error_examples.csv                           # All 88 baseline errors categorized by pattern & subtype
│   └── error_analysis.md                            # Focused 3-pattern error breakdown & proposal
├── experiments/                                     # Isolated candidate experiments (baseline untouched)
│   └── phase6_candidate/
│       ├── README.md
│       ├── candidate_config.json                    # Clause modality rules, thresholds & reference LLM prompt spec
│       ├── run_candidate_experiment.py              # Clause-grounded two-tier extractor, validator & comparator
│       ├── candidate_predictions.json               # Validated two-tier predictions + verbatim evidence clauses
│       ├── candidate_metrics.json                   # Candidate metrics & baseline-vs-candidate deltas
│       ├── candidate_per_jd_metrics.csv             # Side-by-side per-JD baseline vs. candidate comparison
│       └── comparison_report.md                     # Detailed candidate comparison, trade-offs & limitations
└── report/                                          # Final submission reports
    ├── README.md
    ├── results-overview.md                          # Concise 5-minute reviewer overview
    └── final-evaluation-report.md                   # Complete submission report covering Phases 1–6
```

---

## 6. Reproducing All Results

**Requirements:** Python **3.10+** (uses **only the Python standard library** — `argparse`, `collections`, `csv`, `difflib`, `hashlib`, `io`, `json`, `pathlib`, `re`, `statistics`, `sys`; zero external `pip` packages or API keys required).

Run the complete read-only verification and evaluation suite from the repository root:

```bash
# 1. Re-run the Phase 2 read-only dataset & vocabulary audit
python src/audit_datasets.py

# 2. Validate Phase 4 model-blind ground-truth annotations & source SHA-256 hashes
python src/validate_annotations.py

# 3. Recompute Phase 5 baseline metrics & 3-pattern error analysis
python src/evaluate_model.py

# 4. Run the isolated Phase 6 Clause-Grounded Two-Tier candidate experiment
python experiments/phase6_candidate/run_candidate_experiment.py
```

Every script verifies line-ending-normalized SHA-256 checksums (`\r\n` normalized to `\n`) of locked source files before and after execution, exits non-zero on any integrity failure, and produces deterministic, identical outputs across both CRLF and LF checkouts.
