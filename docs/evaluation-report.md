# SkillLens — Phase 5: Model Evaluation & Error Analysis Report

> **Scope & Provenance:** Generated deterministically by [`src/evaluate_model.py`](../src/evaluate_model.py) comparing `data/job-descriptions-tagged.csv` against the Phase 4 model-blind gold standard (`data/gold-standard-annotations.json`) under the locked Phase 3 rubric (`evaluation/evaluation-rubric.md`) and alias policy (`evaluation/normalization-map.json`). No source files, rubrics, or annotations were modified.

---

## 1. Executive Summary & Headline Metrics

Across **`50` job descriptions** (`200` normalized predicted tag instances vs. `228` gold skill annotations across `54` allowed taxonomy skills), the AI skill-tagging model achieves a **Primary Corpus Micro-F1 of `0.7944` (`79.44%`)**, with **Micro-Precision = `0.8500` (`85.00%`)** and **Micro-Recall = `0.7456` (`74.56%`)**.

| Metric Group | Metric | Primary (Normalized) | Strict (Raw-String) | Delta (Normalized − Strict) |
| :--- | :--- | ---: | ---: | ---: |
| **Confusion Counts** | True Positives (`TP`) | `170` | `154` | `+16` |
| | False Positives (`FP`) | `30` | `46` | `-16` |
| | False Negatives (`FN`) | `58` | `74` | `-16` |
| **Primary Corpus (Micro)** | **Micro-Precision** | **`0.8500`** | `0.7700` | `+8.00 pp` |
| | **Micro-Recall** | **`0.7456`** | `0.6754` | `+7.02 pp` |
| | **Micro-F1** | **`0.7944`** | `0.7196` | `+7.48 pp` |
| **Job-Level (Macro, N=50)** | Macro-Precision | `0.8631` | `0.7831` | `+8.00 pp` |
| | Macro-Recall | `0.7373` | `0.6693` | `+6.80 pp` |
| | Macro-F1 | `0.7783` | `0.7060` | `+7.23 pp` |
| **Whole-JD Reliability** | Exact-Set Match Accuracy | `4 / 50` (`8.00%`) | `2 / 50` (`4.00%`) | `+2 JDs` (`+4.00 pp`) |
| **Tiered Recall** | Required-Skill Recall (`178` gold) | `150 / 178` (`84.27%`) | `134 / 178` (`75.28%`) | `+8.99 pp` |
| | Optional-Skill Recall (`50` gold) | `20 / 50` (`40.00%`) | `20 / 50` (`40.00%`) | `+0.00 pp` |

*(True Negatives across unused taxonomy entries per JD are excluded from headline reporting so sparse multi-label non-occurrences do not inflate accuracy.)*

---

## 2. Supplemental Metric Findings & Methodology Notes

### 2.1 Required vs. Optional Recall Stratification
Under normalized scoring, the model recovers **`84.27%` (`150 / 178`)** of required skills, compared with **`40.00%` (`20 / 50`)** of explicitly stated optional skills:

| Optional Cue Phrasing in JD | Recovered (`TP`) | Gold Total | Optional-Skill Recall |
| :--- | ---: | ---: | ---: |
| `"Bonus if you have used"` | 9 | 20 | `0.4500` (`45.00%`) |
| `"Nice to have"` | 7 | 15 | `0.4667` (`46.67%`) |
| `"is a plus, not a must"` | 4 | 15 | `0.2667` (`26.67%`) |

### 2.2 Strict Raw-String Conformance vs. Normalized Semantic Scoring
- **Alias rescues (`6` configured aliases):** Normalized scoring (`Micro-F1 = 0.7944`) credits unambiguous surface aliases (`Excel` [5], `Financial Modeling` [4], `Node` [4], `JS` [1], `ML` [1], `Postgres` [1] — `16` tag instances across `15` JDs).
- **Impact without normalization:** Without alias normalization, those `16` predictions become simultaneous FPs and FNs, lowering **Micro-F1 by `7.48` percentage points (`0.7944 -> 0.7196`)** and changing **Exact-Set Match Accuracy from `8.00%` (``JD034`, `JD038`, `JD048`, `JD050``) to `4.00%` (``JD034`, `JD038``)**.

### 2.3 Zero-Denominator Handling
Per Rubric Section 4.3, `safe_prf()` defines `(P=1, R=1, F1=1)` when both predicted and gold sets are empty, `(P=0, R=0, F1=0)` when one set is empty, and `F1 = 0.0` when `TP = 0`. Across all `50` JDs:
- JDs with `0` predicted tags: `0` (`min = 1` on `JD010`).
- JDs with `0` gold skills: `0` (`min = 4` gold skills).
- JDs with `TP = 0`: `0` in Normalized mode and `0` in Strict Raw-String mode.

---

## 3. Error Distribution Overview

Across all `50` job descriptions under the locked Phase 3 normalized evaluation policy (`TP = 170`, `FP = 30`, `FN = 58`), the model produces **`88` total error instances** (`30` False Positives and `58` False Negatives). Every error maps into one of **three mutually exclusive failure patterns**:

| Pattern ID | Error Pattern | Error Instances | Breakdown (FP / FN) | Share of All 88 Errors | Affected JDs |
| :--- | :--- | ---: | :--- | ---: | ---: |
| **Pattern 1** | Skill Under-Extraction (Multi-Skill List Truncation & Optional-Clause Dropping) | `56` | `0` FP / `56` FN | `63.64%` | `38 / 50` |
| **Pattern 2** | Unconstrained Vocabulary Generation (Out-of-Taxonomy Soft Skills & Non-Canonical Drift) | `20` | `18` FP / `2` FN | `22.73%` | `17 / 50` |
| **Pattern 3** | Employer-Name / Industry Context Leakage (Unsupported In-Taxonomy Skills) | `12` | `12` FP / `0` FN | `13.64%` | `12 / 50` |
| **Total** | **All Primary Evaluation Errors** | **`88`** | **`30` FP / `58` FN** | **`100.00%`** | **`46 / 50`** |

*(Note: In Strict Raw-String evaluation without alias normalization, `16` additional predictions across `15` JDs—`Excel` [5], `Financial Modeling` [4], `Node` [4], `JS` [1], `ML` [1], `Postgres` [1]—fail exact string matching, adding `16` FPs and `16` FNs and lowering Micro-F1 from `0.7944` to `0.7196`.)*

---

## 4. Detailed Breakdown of the Three Error Patterns

### Pattern 1 — Skill Under-Extraction: Multi-Skill List Truncation & Optional-Clause Dropping
- **Magnitude:** **`56` error instances** (`0` FP, `56` FN) — **`63.64%` of all model errors** and **`96.55%` of all False Negatives**, affecting **`38` of `50` JDs**.
- **Observed Mechanism (Hypothesis):** Single-pass flat tag generation is consistent with two extraction omissions (confirming the exact generation dynamics would require prompt/decoding ablations on the original model):
  1. **Hedged / Optional Clause Dropping (`30` FNs; Optional-Skill Recall = `40.00%`):** The model omits `60.0%` (`30 / 50`) of explicitly stated preferred/bonus skills: `"is a plus, not a must"` (`11/15 = 73.3%` missed); `"Bonus if you have used"` (`11/20 = 55.0%` missed); `"Nice to have"` (`8/15 = 53.3%` missed).
  2. **Coordinated Required-List Truncation (`25` FNs across `20` JDs) & Implicit Duty Miss (`1` FN):** Multi-skill required sentences frequently lose trailing skills, alongside `1` functional-entailment miss (`JD024` (`Content Writing`)).
- **Data-Derived JD Examples:**
  - **`JD010` (`HR Intern`, Tarang Media):** Predicted `Recruiting`; missed `HR Operations` (required), `Interviewing` (required), `Microsoft Excel` (optional) (`3` FN).
  - **`JD027` (`Finance Intern`, Tarang Media):** Predicted `Problem Solving; Tally; Financial Modeling`; missed `Accounting` (required), `GST` (required), `Microsoft Excel` (optional) (`3` FN).
  - **`JD002` (`Frontend Developer Intern`, Orbit Logistics):** Predicted `TypeScript; JavaScript; CSS`; missed `HTML` (optional), `React` (required) (`2` FN).
- **Performance Impact:** Caps corpus Micro-Recall at `0.7456` (`74.56%`). Missing `56` valid job skills hides relevant opportunities from students holding those skills.

---

### Pattern 2 — Unconstrained Vocabulary Generation: Out-of-Taxonomy Soft Skills & Non-Canonical Drift
- **Magnitude:** **`20` primary error instances** (`18` FP, `2` paired FN) — **`22.73%` of all primary errors** and **`60.00%` of all False Positives**, affecting **`17` of `50` JDs** (plus `16` raw-string alias mismatches rescued by normalization).
- **Observed Mechanism (Hypothesis):** Predictions include free-text terms outside `data/skill-list.csv`, consistent with unconstrained decoding without a closed vocabulary allowlist:
  1. **Generic Out-of-Taxonomy Labels (`16` FPs):** Emits `Leadership` (`7x`), `Problem Solving` (`3x`), `Teamwork` (`3x`), `Communication` (`2x`), `Time Management` (`1x`), none of which exist in the `54`-skill taxonomy.
  2. **Overly Broad Truncated Labels (`2` FPs + `2` FNs):** `API` instead of `REST APIs` (`JD023`); `Social Media` instead of `Social Media Marketing` (`JD045`).
  3. **Unnormalized Alias Drift (`16` instances rescued in Primary View):** Emits `Excel` [5], `Financial Modeling` [4], `Node` [4], `JS` [1], `ML` [1], `Postgres` [1] instead of canonical taxonomy strings.
- **Data-Derived JD Examples:**
  - **`JD023` (`Backend Developer Intern`, Pebble Health):** Predicted `Node; Docker; API; Python; PostgreSQL; Communication` -> `API` (FP), `Communication` (FP), missed `REST APIs` (paired FN).
  - **`JD045` (`Marketing Intern`, Pebble Health):** Predicted `Email Marketing; Social Media` -> `Social Media` (FP), missed `Social Media Marketing` (paired FN).
  - **`JD001` (`Data Analyst Intern`, Kite Learning):** Predicted `Statistics; Microsoft Excel; Teamwork; Python` -> `Teamwork` (FP).
- **Performance Impact:** Accounts for `60.00%` of all False Positives (`18 / 30`), and without post-hoc alias normalization reduces Strict Raw-String F1 by `7.48` percentage points (`0.7944 -> 0.7196`).

---

### Pattern 3 — Candidate Employer-Name / Industry Context Leakage (Unsupported In-Taxonomy Skills)
- **Magnitude:** **`12` error instances** (`12` FP, `0` FN) — **`13.64%` of all primary errors**, **`40.00%` of all False Positives**, and **`100.0%` of all in-taxonomy False Positives**, affecting **`12` of `50` JDs**.
- **Observed Pattern (Hypothesis):** Unsupported in-taxonomy FPs cluster by `(company, skill)` pair. This pattern is **consistent with company-name leakage**, but **the baseline model was not re-run with the company field hidden**, so causation is unproven; testing it would need an ablation that removes or swaps `company`. Per-skill concentration counts are in `results/leakage_check.csv`. Recurring pairs (`>= 2` occurrences) derived from the data:
  - `Orbit Logistics` -> `SAP` (`4` FPs: `JD004`, `JD040`, `JD044`, `JD047`)
  - `Kosha Fintech` -> `Blockchain` (`3` FPs: `JD018`, `JD030`, `JD035`)
  - `Lumen Cloud Systems` -> `Kubernetes` (`3` FPs: `JD007`, `JD012`, `JD025`)
  - `Nimbus AI Labs` -> `Machine Learning` (`2` FPs: `JD005`, `JD041`)
- **Data-Derived JD Examples:**
  - **`JD004` (`Content Writer Intern`, Orbit Logistics):** Predicted unsupported in-taxonomy tag `SAP` (`1` FP; absent from description).
  - **`JD005` (`Marketing Intern`, Nimbus AI Labs):** Predicted unsupported in-taxonomy tag `Machine Learning` (`1` FP; absent from description).
  - **`JD007` (`Finance Intern`, Lumen Cloud Systems):** Predicted unsupported in-taxonomy tag `Kubernetes` (`1` FP; absent from description).
- **Performance Impact:** Because these predicted tags belong to `skill-list.csv`, an allowlist filter alone cannot catch them without checking textual support in the job description.

---

## 5. Single Proposed Evidence-Based Improvement

### Target Problem
**Pattern 1 — Skill Under-Extraction (`56 / 88 = 63.64%` of all primary errors; Micro-Recall = `0.7456`; Optional-Skill Recall = `0.4000`, alongside `25` dropped explicit required skills).**

### Proposed Change: Clause-Grounded Two-Tier Structured Extraction (`required_skills` + `optional_skills`)
Replace flat semicolon tag generation with a **structured JSON extraction schema** that separates extraction into `required_skills` and `optional_skills`, requiring each item to cite a verbatim supporting clause from the job description before unioning `required_skills ∪ optional_skills`:
1. Scan every requirement clause sequentially and extract all skills in coordinated lists into `required_skills`.
2. Route preferred/hedged clauses (`Bonus`, `Nice to have`, `is a plus, not a must`) into `optional_skills` instead of dropping them.

### Why This Change Should Help
- **Addresses optional/hedged omissions:** Dedicated `optional_skills` slots target the `60.0%` (`30 / 50`) optional-skill miss rate.
- **Addresses multi-skill list omissions:** Per-clause evidence grounding targets the `25` explicit required-skill omissions across `20` JDs (`JD002`, `JD003`, `JD008`, `JD009`).

### Potential Trade-Offs
1. **Over-extraction risk:** Exhaustive recall prompts can extract generic nouns unless constrained by closed-taxonomy validation.
2. **Higher output token budget:** Structured JSON with evidence clauses uses more output tokens than a flat tag string.
3. **Downstream tier weighting:** Recovering optional skills raises average tags per JD toward the gold mean (`4.56` vs. baseline `4.00`); downstream rankers should weight `optional_skills` below `required_skills`.

### Concrete Evaluation Test & Target Criteria
1. Evaluate on a **held-out benchmark** of unseen or reworded JDs annotated model-blind under the locked rubric, comparing Control (flat tags) vs. Treatment (two-tier clause-grounded JSON) at `temperature = 0`.
2. **Targets:** Micro-F1 >= `0.8550` (vs. `0.7944` baseline), Micro-Recall >= `0.8800` (vs. `0.7456`), Optional-Skill Recall >= `0.8000` (vs. `0.4000`), Required-Skill Recall >= `0.9200` (vs. `0.8427`), and Micro-Precision >= `0.8400` (vs. `0.8500`).

---

## 6. Known Limitations & Reproducibility Verification

### Known Limitations
1. **In-Sample Template-Derived Benchmark (`50` JDs):** All `50` job descriptions (`40–52` words) follow structured internship templates across `10` role titles. Performance on this corpus does not establish generalization to messy real-world job postings.
2. **Causal Explanations Are Hypotheses:** Explanations for baseline error patterns (such as single-pass list truncation or employer-name leakage) are hypotheses consistent with observed predictions; proving causation would require controlled prompt/input ablations on the original model.
3. **Unused Taxonomy Slice:** `9` of the `54` approved skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) have zero ground-truth positives in this sample (`3` appear as unsupported FPs; `6` never appear).
4. **Single-Annotator Ground Truth & Flat Output Format:** Ground-truth annotations come from a single model-blind annotator, and primary set matching weights required and optional skills equally.

### Input Integrity Fingerprints (Line-Ending-Normalized SHA-256 Verified Before & After Run)
- `data/job-descriptions-tagged.csv`: `9ca7b9560cd12d372a61197807cf2f553dfdd10b691a426bc9429dea6c9e4753`
- `data/skill-list.csv`: `e4d7c48930ca2c361ebf7adf0220b16f50dcf2d41914ac56eda18e7c578c0767`
- `data/gold-standard-annotations.json`: `1b181d08a9eedd0c33ea9f88192b933a59e8d9a3b297628e20414fe89da549cd`
- `evaluation/evaluation-rubric.md`: `5fbb6cbd97c66b22c97ba35f95dc3f2106322fe87f13842deec0282e7c4157c1`
- `evaluation/normalization-map.json`: `a895c57e7285fc86adf603da7b5cec6f7c970c0e77a75626e317fb01c8110b2c`
