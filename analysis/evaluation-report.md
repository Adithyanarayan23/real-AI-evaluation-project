# SkillLens — Phase 5: Model Evaluation & Error Analysis Report

> **Scope & Provenance:** Generated deterministically by [`src/evaluate_model.py`](../src/evaluate_model.py) comparing `data/job-descriptions-tagged.csv` against the Phase 4 model-blind gold standard (`data/gold-standard-annotations.json`) under the locked Phase 3 rubric (`evaluation/evaluation-rubric.md`) and alias policy (`evaluation/normalization-map.json`). No source files, rubrics, or annotations were modified.

---

## 1. Executive Summary & Headline Metrics

Across **50 job descriptions** (`200` predicted tag instances vs. `228` gold skill annotations across `54` allowed taxonomy skills), the AI skill-tagging model achieves a **Primary Corpus Micro-F1 of `0.7944` (`79.44%`)**, with **Micro-Precision = `0.8500` (`85.00%`)** and **Micro-Recall = `0.7456` (`74.56%`)**.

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

*(True Negatives across the unused taxonomy entries per JD are intentionally excluded from headline reporting so sparse multi-label non-occurrences never inflate perceived accuracy.)*

---

## 2. Supplemental Metric Findings & Methodology Notes

### 2.1 Required vs. Optional Recall Stratification
While the model recovers **`84.27%` (`150 / 178`)** of mandatory/daily required skills under normalized scoring, it recovers only **`40.00%` (`20 / 50`)** of explicitly stated preferred/optional skills. Breaking optional recall down by cue phrasing shows strong sensitivity to negative hedging:

| Optional Cue Phrasing in JD | Recovered (`TP`) | Gold Total | Optional-Skill Recall |
| :--- | ---: | ---: | ---: |
| `"Bonus if you have used"` | 9 | 20 | `0.4500` (`45.00%`) |
| `"Nice to have"` | 7 | 15 | `0.4667` (`46.67%`) |
| `"is a plus, not a must"` | 4 | 15 | `0.2667` (`26.67%`) |

### 2.2 Strict Raw-String Conformance vs. Normalized Semantic Scoring
- **Why both views matter:** Normalized scoring (`Micro-F1 = 0.7944`) measures *semantic skill extraction quality* by crediting 6 unambiguous surface aliases (`Excel` [5], `Financial Modeling` [4], `Node` [4], `JS` [1], `ML` [1], `Postgres` [1] — `16` tag instances across `15` JDs, all occurring on `required` skills).
- **Production impact without normalization:** If downstream student-to-job matching performs exact string joins against `skill-list.csv` without a normalization layer, those `16` valid extractions turn into simultaneous False Positives and False Negatives, dropping **Micro-F1 by `7.48` percentage points (`0.7944 → 0.7196`)** and cutting **Exact-Set Match Accuracy in half (`8.00%` [`JD034, JD038, JD048, JD050`] → `4.00%` [`JD034, JD038`])**.

### 2.3 Zero-Denominator Handling
Per Rubric Section 4.3, `safe_prf()` defines `(P=1, R=1, F1=1)` when both predicted and gold sets are empty, `(P=0, R=0, F1=0)` when exactly one set is empty, and `F1 = 0.0` whenever `P + R = 0` (`TP = 0`). Empirically across the 50 JDs:
- JDs with `0` predicted tags: `0` (`min = 1` tag on `JD010`).
- JDs with `0` gold skills: `0` (`min = 4` gold skills).
- JDs with `TP = 0` (`P + R = 0 → F1 = 0.0` guard): `0` in Normalized mode and `0` in Strict Raw-String mode (every JD achieved at least `1` TP; all zero-denominator branches are verified via `run_unit_assertions()`).

---

## 3. Error Distribution Overview

Across all 50 job descriptions under the locked Phase 3 normalized evaluation policy (`TP = 170`, `FP = 30`, `FN = 58`), the model produces **`88` total error instances** (`30` False Positives and `58` False Negatives). Every error maps cleanly into one of **three mutually exclusive mechanistic failure patterns**:

| Pattern ID | Error Pattern | Error Instances | Breakdown (FP / FN) | Share of All 88 Errors | Affected JDs |
| :--- | :--- | ---: | :--- | ---: | ---: |
| **Pattern 1** | Skill Under-Extraction (List Truncation & Optional-Clause Dropping) | `56` | `0` FP / `56` FN | `63.64%` | `38 / 50` |
| **Pattern 2** | Unconstrained Vocabulary Generation (Soft Skills & Non-Canonical Drift) | `20` | `18` FP / `2` FN | `22.73%` | `17 / 50` |
| **Pattern 3** | Employer-Name / Industry Context Leakage (Hallucinated In-Taxonomy Skills) | `12` | `12` FP / `0` FN | `13.64%` | `12 / 50` |
| **Total** | **All Primary Evaluation Errors** | **`88`** | **`30` FP / `58` FN** | **`100.00%`** | **`46 / 50`** |

*(Note: In Strict Raw-String evaluation without alias normalization, `16` additional predictions across `15` JDs—`Excel` [5], `Financial Modeling` [4], `Node` [4], `JS` [1], `ML` [1], `Postgres` [1]—fail exact string matching, adding 16 FPs and 16 FNs and lowering Micro-F1 from `0.7944` to `0.7196`.)*

---

## 4. Detailed Breakdown of the Three Error Patterns

### Pattern 1 — Skill Under-Extraction: Multi-Skill List Truncation & Optional-Clause Dropping
- **Magnitude:** **`56` error instances** (`0` FP, `56` FN) — **`63.64%` of all model errors** and **`96.55%` of all False Negatives**, affecting **`38` of 50 JDs**.
- **Why it occurs:** Single-pass flat tag generation suffers from two extraction omissions:
  1. **Hedged / Optional Clause Dropping (`30` FNs; Optional-Skill Recall = `40.00%`):** The model omits `60.0%` (`30 / 50`) of explicitly stated preferred/bonus skills. Omission is sharpest on hedged phrasing `"... is a plus, not a must."` (`11 / 15 = 73.3%` missed; recall `26.67%`), where the partial negation `"not a must"` causes the model to discard desirable skills, alongside `"Bonus if you have used ..."` (`11 / 20 = 55.0%` missed) and `"Nice to have: ..."` (`8 / 15 = 53.3%` missed).
  2. **Coordinated Required-List Truncation (`25` FNs) & Implicit Duty Miss (`1` FN):** When a sentence lists 3–5 required skills, the model frequently stops early after 1–3 tags (missing `25` explicit required skills across `21` JDs), and on `JD024` it misses `Content Writing` entailed by `"You will write guides and product pages."`
- **Concrete JD Examples:**
  - **`JD010` (`HR Intern`, Tarang Media):** JD states `"You will use Recruiting, Interviewing and HR Operations every day. Microsoft Excel is a plus, not a must."` Model predicts only `Recruiting`, missing required `Interviewing` and `HR Operations` plus optional `Microsoft Excel` (`3` FNs; JD Recall = `0.2500`).
  - **`JD043` (`Backend Developer Intern`, Pebble Health):** JD states `"Required: REST APIs, PostgreSQL and Node.js. Nice to have: Git."` Model predicts `Node; Git`, capturing optional `Git` and required `Node.js` (via alias) while dropping required `REST APIs` and `PostgreSQL` (`2` FNs; JD Recall = `0.5000`).
  - **`JD001` (`Data Analyst Intern`, Kite Learning):** JD states `"Data Cleaning is a plus, not a must."` Model predicts `Statistics; Microsoft Excel; Teamwork; Python`, dropping optional `Data Cleaning` (`1` FN).
- **Performance Impact:** Directly caps corpus Micro-Recall at `0.7456` (`74.56%`). In the student-matching product, missing `56` valid job skills hides relevant internship opportunities from qualified students who hold those exact skills.

---

### Pattern 2 — Unconstrained Vocabulary Generation: Out-of-Taxonomy Soft Skills & Non-Canonical Drift
- **Magnitude:** **`20` primary error instances** (`18` FP, `2` paired FN) — **`22.73%` of all primary errors** and **`60.00%` of all False Positives**, affecting **`17` of 50 JDs** (plus `16` raw-string alias mismatches rescued by normalization).
- **Why it occurs:** Instead of selecting strictly from `data/skill-list.csv`, the model generates unconstrained free-text phrases from general pretraining:
  1. **Generic Soft Skills (`16` FPs):** Emits `Leadership` (`7x`), `Teamwork` (`3x`), `Problem Solving` (`3x`), `Communication` (`2x`, triggered by the universal `"Good communication matters in this team."` boilerplate), and `Time Management` (`1x`), none of which exist in the 54-skill platform taxonomy.
  2. **Overly Broad Truncated Labels (`2` FPs + `2` FNs):** Emits bare `API` instead of `REST APIs` (`JD023`) and bare `Social Media` instead of `Social Media Marketing` (`JD045`), simultaneously incurring 1 FP and 1 FN on each JD.
  3. **Unnormalized Alias Drift (`16` instances rescued in Primary View):** Emits `Excel` (`5x`), `Financial Modeling` (`4x`), `Node` (`4x`), `JS` (`1x`), `ML` (`1x`), and `Postgres` (`1x`) instead of canonical taxonomy strings.
- **Concrete JD Examples:**
  - **`JD023` (`Backend Developer Intern`, Pebble Health):** JD states `"We need someone who knows Python, Docker, Node.js and REST APIs. ... Good communication matters in this team."` Model predicts `Node; Docker; API; Python; PostgreSQL; Communication` — emitting out-of-taxonomy `Communication` (`1` FP from boilerplate) and over-broad `API` (`1` FP + `1` paired FN for `REST APIs`), plus unnormalized `Node`.
  - **`JD045` (`Marketing Intern`, Pebble Health):** JD states `"You will use Copywriting, Email Marketing and Social Media Marketing every day."` Model predicts `Email Marketing; Social Media` — truncating `Social Media Marketing` into non-taxonomy `Social Media` (`1` FP + `1` paired FN).
  - **`JD003` (`Backend Developer Intern`, Vayu Mobility):** JD lists technical backend requirements with no leadership duties; model injects `Leadership` (`1` FP).
- **Performance Impact:** Accounts for `60.0%` of all False Positives (`18 / 30`), reducing Micro-Precision by `~9` percentage points, and without post-hoc alias normalization reduces Strict Raw-String F1 by another `7.48` percentage points (`0.7944 -> 0.7196`).

---

### Pattern 3 — Employer-Name / Industry Context Leakage (Hallucinated In-Taxonomy Skills)
- **Magnitude:** **`12` error instances** (`12` FP, `0` FN) — **`13.64%` of all primary errors**, **`40.00%` of all False Positives**, and **`100.0%` of all in-taxonomy False Positives**, affecting **`12` of 50 JDs**.
- **Why it occurs:** When formatting the prompt input, passing the employer's company name (`Orbit Logistics`, `Lumen Cloud Systems`, `Kosha Fintech`, `Nimbus AI Labs`) causes the LLM to associate the company's industry vertical with stereotypical enterprise tools in its weights, hallucinating valid taxonomy skills that have zero textual basis in the role description:
  - `Orbit Logistics` → `SAP` (`4` FPs: `JD004`, `JD040`, `JD044`, `JD047`)
  - `Lumen Cloud Systems` → `Kubernetes` (`3` FPs: `JD007`, `JD012`, `JD025`)
  - `Kosha Fintech` → `Blockchain` (`3` FPs: `JD018`, `JD030`, `JD035`)
  - `Nimbus AI Labs` → `Machine Learning` (`2` FPs: `JD005`, `JD041`)
- **Concrete JD Examples:**
  - **`JD007` (`Finance Intern`, Lumen Cloud Systems):** JD states `"You will help close the books each month. We need someone who knows Financial Modelling, Microsoft Excel, Accounting and GST. Bonus if you have used Tally."` Model predicts `Kubernetes` (`1` FP) purely from `"Lumen Cloud Systems"`.
  - **`JD030` (`HR Intern`, Kosha Fintech):** JD states `"Required: Microsoft Excel, HR Operations and Recruiting. Interviewing is a plus, not a must."` Model predicts `Blockchain` (`1` FP) purely from `"Kosha Fintech"`.
  - **`JD004` (`Content Writer Intern`, Orbit Logistics) & `JD005` (`Marketing Intern`, Nimbus AI Labs):** Model predicts `SAP` on a Content Writer role (`JD004`) and `Machine Learning` on a Marketing role (`JD005`) solely due to company names.
- **Performance Impact:** Particularly harmful to student job-matching trust: unlike out-of-taxonomy soft skills (which could be filtered by a simple allowlist), `SAP`, `Kubernetes`, `Blockchain`, and `Machine Learning` **are valid entries in `skill-list.csv`**, meaning an allowlist filter cannot catch them—they actively route engineering/cloud/ML students to unrelated HR, Finance, Content Writing, and Marketing internships.

---

## 5. Single Proposed Evidence-Based Improvement

### Target Problem
**Pattern 1 — Skill Under-Extraction (`56 / 88 = 63.64%` of all primary errors; Micro-Recall = `0.7456`; Optional-Skill Recall = `0.4000`, and `0.2667` on `"is a plus, not a must"` clauses, alongside `25` dropped explicit required skills).**

### Proposed Change: Clause-Grounded Two-Tier Structured Extraction (`required_skills` + `optional_skills`)
Replace single-pass flat semicolon tag generation with a **structured JSON extraction schema** that separates skill extraction into two explicit arrays—`required_skills` and `optional_skills`—where each item must cite its verbatim supporting clause from the job description (`{"skill": "<enum from skill-list.csv>", "tier": "required" | "optional", "evidence_clause": "<verbatim sentence>"}`), before deterministically unioning `required_skills ∪ optional_skills` into the job's canonical tag set:
1. Explicitly instruct the model to scan every requirement clause sequentially and extract **every** skill in coordinated lists (`X, Y, Z and W`) into `required_skills`.
2. Explicitly instruct the model that preferred/hedged clauses (`"Bonus if you have used ..."`, `"Nice to have: ..."`, and `"... is a plus, not a must."`) **must** be extracted into `optional_skills` rather than discarded.

*(Note: Not implemented in this phase per Phase 5 scope boundaries.)*

### Why This Change Should Help
- **Eliminates optional/hedged ambiguity:** Giving `"Bonus"`, `"Nice to have"`, and `"plus, not a must"` skills a dedicated `optional_skills` slot removes the implicit binary threshold that currently causes the model to drop `60.0%` of optional skills (`73.3%` on `"not a must"`).
- **Prevents early stopping on multi-skill lists:** Requiring `evidence_clause` alignment per extracted item forces exhaustive enumeration across 4–5 item requirement lists (directly addressing multi-skill truncations like `JD010`, `JD027`, `JD043`, and `JD049`).

### Potential Trade-Offs
1. **Over-extraction / Precision sensitivity:** Prompting for exhaustive recall across both required and optional clauses could tempt the model to extract generic task nouns (`"APIs"` in `JD013`) or boilerplate (`"communication"`) if enum/evidence constraints are loosely followed.
2. **Higher output token budget & latency:** Emitting structured JSON objects with evidence spans uses ~2.5x more output tokens than a 4-tag semicolon string, modestly increasing cost/latency during job-ingestion batch runs.
3. **Downstream ranking calibration:** Recovering optional skills increases average tags per JD toward the gold mean (`4.56` vs. current `4.00`); if downstream student matching weights all flat tags identically, optional skills should ideally carry lower match weight than required skills using the preserved `tier` field.

### Concrete Evaluation Test
1. Construct a **held-out 50-JD benchmark** stratified across the same 10 internship tracks (5 JDs per track) and annotated model-blind under the locked Phase 3 rubric, while retaining the current 50-JD dataset (`JD001`–`JD050`) as a development regression check.
2. Run an **offline A/B evaluation** on the same base LLM at `temperature = 0`:
   - **Control (A):** Existing flat semicolon-tag prompt + locked Phase 3 normalization.
   - **Treatment (B):** Proposed Two-Tier Clause-Grounded JSON prompt + identical Phase 3 normalization (`src/evaluate_model.py`).

### Measurable Success Criteria
- **Primary Metric:** Corpus **Micro-F1** improves by **≥ +6.0 percentage points** (from `0.7944` baseline to **≥ `0.8550`**), driven by **Micro-Recall** rising from `0.7456` to **≥ `0.8800`**.
- **Sub-Metric Targets:** **Optional-Skill Recall** increases from `0.4000` to **≥ `0.8000`**, and **Required-Skill Recall** increases from `0.8427` to **≥ `0.9200`**.
- **Precision Guardrail:** Corpus **Micro-Precision** does not regress by more than `1.0` percentage point (remains **≥ `0.8400`** vs. `0.8500` baseline).

---

## 6. Limitations & Reproducibility Verification

### Methodological & Dataset Limitations
1. **Synthetic Template Homogeneity (50 JDs):** All 50 job descriptions are concise (`40–52` words), cleanly structured internship postings spanning 10 role titles with uniform requirement/optional phrasing and identical team boilerplate (`"Good communication matters in this team."`). Real-world job postings exhibit messier formatting, bullet lists, implicit domain jargon, and multi-paragraph company blurbs where company-context leakage (Pattern 3) could be even larger.
2. **Unused Taxonomy Slice:** Nine of the 54 approved skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) have zero ground-truth positives in this 50-JD sample (`3` appear as hallucinated FPs; `6` never appear at all), so recall on those 9 skills cannot be estimated from this sample alone.
3. **Flat Tag Output Format:** Because `model_tags` is an unweighted flat list, primary evaluation weights required and optional skills equally in set matching; production matching systems often benefit from tier-weighted ranking.

### Input Integrity Fingerprints (Line-Ending-Normalized SHA-256 Verified Before & After Run)
- `data/job-descriptions-tagged.csv`: `9ca7b9560cd12d372a61197807cf2f553dfdd10b691a426bc9429dea6c9e4753`
- `data/skill-list.csv`: `e4d7c48930ca2c361ebf7adf0220b16f50dcf2d41914ac56eda18e7c578c0767`
- `data/gold-standard-annotations.json`: `1b181d08a9eedd0c33ea9f88192b933a59e8d9a3b297628e20414fe89da549cd`
- `evaluation/evaluation-rubric.md`: `5fbb6cbd97c66b22c97ba35f95dc3f2106322fe87f13842deec0282e7c4157c1`
- `evaluation/normalization-map.json`: `a895c57e7285fc86adf603da7b5cec6f7c970c0e77a75626e317fb01c8110b2c`
