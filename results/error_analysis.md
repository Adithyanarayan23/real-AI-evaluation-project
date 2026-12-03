# SkillLens — Phase 5: Error Analysis & Proposed Improvement

> Generated deterministically by [`src/evaluate_model.py`](../src/evaluate_model.py). Complete instance-level error records (all `88` primary errors) are exported in [`results/error_examples.csv`](./error_examples.csv).

---

## 1. Error Distribution Overview

Across all `50` job descriptions under the locked Phase 3 normalized evaluation policy (`TP = 170`, `FP = 30`, `FN = 58`), the model produces **`88` total error instances** (`30` False Positives and `58` False Negatives). Every error maps into one of **three mutually exclusive failure patterns**:

| Pattern ID | Error Pattern | Error Instances | Breakdown (FP / FN) | Share of All 88 Errors | Affected JDs |
| :--- | :--- | ---: | :--- | ---: | ---: |
| **Pattern 1** | Skill Under-Extraction (Multi-Skill List Truncation & Optional-Clause Dropping) | `56` | `0` FP / `56` FN | `63.64%` | `38 / 50` |
| **Pattern 2** | Unconstrained Vocabulary Generation (Out-of-Taxonomy Soft Skills & Non-Canonical Drift) | `20` | `18` FP / `2` FN | `22.73%` | `17 / 50` |
| **Pattern 3** | Employer-Name / Industry Context Leakage (Unsupported In-Taxonomy Skills) | `12` | `12` FP / `0` FN | `13.64%` | `12 / 50` |
| **Total** | **All Primary Evaluation Errors** | **`88`** | **`30` FP / `58` FN** | **`100.00%`** | **`46 / 50`** |

*(Note: In Strict Raw-String evaluation without alias normalization, `16` additional predictions across `15` JDs—`Excel` [5], `Financial Modeling` [4], `Node` [4], `JS` [1], `ML` [1], `Postgres` [1]—fail exact string matching, adding `16` FPs and `16` FNs and lowering Micro-F1 from `0.7944` to `0.7196`.)*

---

## 2. Detailed Breakdown of the Three Error Patterns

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

## 3. Single Proposed Evidence-Based Improvement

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
