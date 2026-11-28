# SkillLens — Evaluating the Reliability of AI-Generated Job Skill Tags

**Final Evaluation Report**

---

## 1. Executive Summary

- **Objective:** Evaluate the reliability of AI-generated job skill tags used to match students to internship opportunities, establish an auditable ground-truth benchmark, diagnose systematic failure patterns, and prototype one targeted improvement.
- **Dataset Overview:** `50` fictional internship job descriptions (`JD001`–`JD050` across `10` role tracks and `10` companies, containing `200` total model-predicted tag instances across `61` unique strings) evaluated against an approved closed taxonomy of `54` canonical skills (`data/skill-list.csv`).
- **Evaluation Methodology:** Before scoring, we audited the raw CSVs in read-only mode, locked an explicit evaluation rubric and a `6`-entry synonym normalization policy (`evaluation/`), and manually annotated all `50` job descriptions **model-blind** (`model_tags` hidden) with verbatim textual evidence (`228` gold skill instances: `178` required, `50` optional across `45` unique canonical skills).
- **Baseline Performance:** Under primary normalized scoring, the baseline AI tagger achieved **Micro-Precision = `0.8500` (`85.00%`)**, **Micro-Recall = `0.7456` (`74.56%`)**, and **Micro-F1 = `0.7944` (`79.44%`)** (`TP = 170`, `FP = 30`, `FN = 58`), with **Exact-Set Match = `4 / 50` (`8.00%`)**. Without alias normalization (strict raw-string matching), Micro-F1 drops to **`0.7196` (`-7.48 pp`)** and Exact-Set Match drops to **`2 / 50` (`4.00%`)**.
- **Primary Failure Patterns (`88` Total Primary Errors):**
  1. **Skill Under-Extraction & Optional-Clause Dropping (`56 / 88` errors = `63.64%`):** Dropped `60.0%` (`30 / 50`) of optional/preferred skills (`73.3%` dropped when phrased as `"... is a plus, not a must."`) and truncated `25` explicit required skills in multi-skill lists (`+1` implicit duty skill).
  2. **Unconstrained Vocabulary & Non-Canonical Tags (`20 / 88` errors = `22.73%`):** Emitted `16` out-of-taxonomy soft skills (`Leadership`, `Teamwork`, `Problem Solving`, `Communication`, `Time Management`) and `2` overly broad truncated tags (`API`, `Social Media` — each causing `1` FP + `1` paired FN), plus `16` raw alias variants rescued by normalization.
  3. **Employer / Industry Context Leakage (`12 / 88` errors = `13.64%`; `100%` of in-taxonomy FPs):** Hallucinated canonical tech skills (`SAP`, `Kubernetes`, `Blockchain`, `Machine Learning`) purely from employer company names (`Orbit Logistics`, `Lumen Cloud Systems`, `Kosha Fintech`, `Nimbus AI Labs`).
- **Improvement Approach & Candidate Performance:** In an isolated experiment (`experiments/phase6_candidate/`), we implemented a **deterministic offline Clause-Grounded Two-Tier Extractor** (`required_skills` + `optional_skills` with clause-modality classification, company-header exclusion, closed-taxonomy longest-span matching, and output validation). On the `JD001`–`JD050` regression benchmark, errors fell from `88` to `1` (**Micro-Precision = `1.0000`**, **Micro-Recall = `0.9956`**, **Micro-F1 = `0.9978`**, **Optional Recall = `1.0000`**, **Exact-Set Match = `49 / 50 = 98.00%`**), missing only `1` implicit functional entailment (`Content Writing` on `JD024`).
- **Key Caveats:** The candidate is a **deterministic rule-and-taxonomy proof of concept** (not a live LLM inference run) evaluated on the **same 50-JD development corpus** whose error structure informed its design, and `227 / 228` gold skills in this synthetic dataset appear verbatim in clean template sentences. The `0.9978` F1 score confirms structural error elimination on this benchmark, **not** generalization to noisy real-world job postings.

---

## 2. Dataset & Evaluation Setup

### 2.1 Corpus & Controlled Taxonomy
- **Job Descriptions (`data/job-descriptions-tagged.csv`):** `50` uniquely identified records (`JD001`–`JD050`, `40–52` words each), balanced across `10` internship titles (`5` JDs per title: Data Analyst, Frontend Developer, Backend Developer, Content Writer, Marketing, UI/UX Design, Finance, Machine Learning, Customer Support, and HR) and `10` fictional companies. Each JD contains a role/company opening line, a core responsibility sentence, a primary required-skill sentence, an optional/preferred-skill sentence, the universal sentence `"Good communication matters in this team."`, and a stipend line.
- **Approved Skill Taxonomy (`data/skill-list.csv`):** `54` unique canonical skills (`AWS` through `Zendesk`). Nine taxonomy skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) never appear in any JD's duties or requirements (`3` of those `9`—`Blockchain`, `Kubernetes`, `SAP`—nonetheless appear as hallucinated baseline predictions).

### 2.2 Closed-World Policy & Model-Blind Ground Truth
- **Closed-World Constraint:** Every ground-truth label must belong to the `54` skills in `data/skill-list.csv`. Competencies outside the list (such as generic team `"communication"`) are never added to gold sets and never penalize the model as False Negatives; conversely, unmappable out-of-taxonomy model predictions count as False Positives because downstream student profile matching only indexes approved skills.
- **Model-Blind Annotation (`Phase 4`):** All `50` JDs were annotated manually using only `jd_id`, `title`, `description`, and `skill-list.csv`, with `model_tags` completely hidden. Every gold skill in [`data/gold-standard-annotations.json`](../data/gold-standard-annotations.json) records its `requirement_tier` (`required` or `optional`), `annotation_basis` (`explicit` [227] or `functional_entailment` [1, `JD024`]), and a verified verbatim `evidence_span` substring (`src/validate_annotations.py`).
- **Required vs. Optional Skill Policy:** Both mandatory/daily skills (`178` instances) and explicitly stated preferred/bonus skills (`50` instances: `"Bonus if you have used ..."`, `"Nice to have: ..."`, `"... is a plus, not a must."`) are included in the primary ground-truth set $G_i = G_i^{\text{req}} \cup G_i^{\text{opt}}$. In student job matching, employer-stated bonus skills are genuine matching signals (and several internships frame even core domain skills like `Machine Learning` on `JD038` or `Accounting` on `JD047` as optional for first-time interns). Retaining `requirement_tier` enables separate Required-Skill vs. Optional-Skill Recall diagnostics without shifting metric denominators.

### 2.3 Normalization Policy & Metrics
- **Locked 1:1 Alias Normalization (`evaluation/normalization-map.json`):** Six unambiguous surface equivalents are normalized before primary scoring: `Excel` → `Microsoft Excel`, `Financial Modeling` → `Financial Modelling` (US/UK spelling), `Node` → `Node.js`, `Postgres` → `PostgreSQL`, `JS` → `JavaScript`, and `ML` → `Machine Learning`. Overly broad or truncated terms (`API` vs. `REST APIs`; `Social Media` vs. `Social Media Marketing`) and distinct taxonomy neighbors (`Research` vs. `User Research`; `Copy Editing` vs. `Copywriting` vs. `Content Writing`) are deliberately **not** merged.
- **Metric Hierarchy:** Corpus **Micro-Averaged Precision, Recall, and F1** serve as the primary headline metrics (weighting each skill-tag link equally across JDs that range from `1` to `7` predicted tags), supplemented by per-JD Macro averages, Exact-Set Match rate, Required vs. Optional Recall, and Strict Raw-String metrics (without alias resolution). True Negatives are excluded so sparse non-occurrences across unused taxonomy skills cannot inflate scores.

---

## 3. Baseline Results

| Metric | Primary (Normalized) | Strict (Raw-String) | Plain-Language Interpretation |
| :--- | ---: | ---: | :--- |
| **True Positives (`TP`)** | `170` | `154` | Valid job skills correctly tagged by the model |
| **False Positives (`FP`)** | `30` | `46` | Unsupported or out-of-taxonomy tags emitted (`15.0%` of normalized predictions) |
| **False Negatives (`FN`)** | `58` | `74` | Legitimate job skills missed by the model (`25.4%` of gold skills) |
| **Micro-Precision** | **`0.8500` (`85.00%`)** | `0.7700` (`77.00%`) | When the model emits a tag, it is genuinely supported `85%` of the time (`77%` without alias mapping) |
| **Micro-Recall** | **`0.7456` (`74.56%`)** | `0.6754` (`67.54%`) | Out of all `228` real skills across the `50` JDs, the model captures `74.6%` and misses `25.4%` |
| **Micro-F1** | **`0.7944` (`79.44%`)** | `0.7196` (`71.96%`) | Harmonic balance of Precision and Recall across all tag decisions (`+7.48 pp` lift from alias normalization) |
| **Macro-F1 (`50` JDs)** | `0.7783` (`77.83%`) | `0.7060` (`70.60%`) | Average per-posting F1 treating every job description equally |
| **Exact-Set Match** | `4 / 50` (`8.00%`) | `2 / 50` (`4.00%`) | Only `4` of `50` postings (`JD034, JD038, JD048, JD050`) have zero tagging errors (`92%` have ≥1 error) |
| **Required-Skill Recall** | `150 / 178` (`84.27%`) | `134 / 178` (`75.28%`) | Captures `84.3%` of mandatory daily skills (`16` of which relied on surface aliases like `Excel` or `Node`) |
| **Optional-Skill Recall** | `20 / 50` (`40.00%`) | `20 / 50` (`40.00%`) | Captures only `40.0%` of preferred/bonus skills (`60.0%` missed) |

**What these numbers mean for students:** Roughly **1 in 7 predicted tags (`15%`) is wrong**, risking mismatched recommendations, while **more than 1 in 4 real job skills (`25.4%`) is missing**, hiding relevant internships from qualified students—and `92%` of postings contain at least one tagging defect.

---

## 4. Error Analysis (`88` Primary Error Instances)

Every single baseline error (`30` FPs + `58` FNs = `88` instances; full log in [`results/error_examples.csv`](../results/error_examples.csv)) maps into one of three concrete failure mechanisms:

### Pattern 1 — Under-Extraction & Optional-Skill Omission (`56 / 88` Errors = `63.64%`; `0` FP, `56` FN across `38` JDs)
- **Mechanism:** Single-pass flat tag generation drops `30 / 50` (`60.0%`) optional skills—especially when hedged with `"is a plus, not a must"` (`11 / 15 = 73.3%` missed; `26.67%` recall), `"Bonus if you have used"` (`55.0%` missed), or `"Nice to have"` (`53.3%` missed)—and stops early on 3–5 skill requirement lists (`25` explicit required FNs across `21` JDs, plus `1` functional-entailment FN on `JD024`).
- **Representative Examples:**
  - `JD010` (*HR Intern, Tarang Media*): Requires `Recruiting, Interviewing and HR Operations` + optional `Microsoft Excel`; model predicts only `Recruiting` (`3` FNs, JD Recall = `0.2500`).
  - `JD043` (*Backend Developer Intern, Pebble Health*): Requires `REST APIs, PostgreSQL and Node.js` + optional `Git`; model predicts `Node; Git`, dropping mandatory `REST APIs` and `PostgreSQL` (`2` FNs).
  - `JD001` (*Data Analyst Intern, Kite Learning*): States `"Data Cleaning is a plus, not a must."` Model omits `Data Cleaning` (`1` FN).
- **Impact:** Primary driver of low recall (`0.7456`), concealing suitable roles from qualified students.

### Pattern 2 — Unconstrained Vocabulary & Non-Canonical Tags (`20 / 88` Errors = `22.73%`; `18` FP, `2` FN across `17` JDs)
- **Mechanism:** Without closed-world decoding against `skill-list.csv`, the model emits `16` generic soft-skill FPs (`Leadership` [7], `Teamwork` [3], `Problem Solving` [3], `Communication` [2] from team boilerplate, `Time Management` [1]) and `2` overly broad truncated tags (`API` for `REST APIs` on `JD023`; `Social Media` for `Social Media Marketing` on `JD045`, each causing `1` FP + `1` paired FN). In raw-string mode, `16` additional alias instances (`Excel`, `Financial Modeling`, `Node`, `JS`, `ML`, `Postgres`) also fail exact matching.
- **Representative Examples:**
  - `JD023` (*Backend Developer Intern, Pebble Health*): Emits `Communication` (`1` FP) and `API` (`1` FP + `1` FN for `REST APIs`).
  - `JD045` (*Marketing Intern, Pebble Health*): Truncates `Social Media Marketing` into `Social Media` (`1` FP + `1` FN) while also dropping `Copywriting` and `Canva`.
- **Impact:** Accounts for `60.0%` of all False Positives and causes a `-7.48 pp` F1 drop if downstream systems match raw strings without normalization.

### Pattern 3 — Employer / Industry Context Leakage (`12 / 88` Errors = `13.64%`; `12` FP, `0` FN across `12` JDs)
- **Mechanism:** Passing `company` in the model input causes company-name priors to leak stereotypical industry tools onto unrelated roles—accounting for **`100%` of all in-taxonomy False Positives**:
  - `Orbit Logistics` → `SAP` (`JD004` Content Writer, `JD040` HR, `JD044` Content Writer, `JD047` Finance)
  - `Lumen Cloud Systems` → `Kubernetes` (`JD007` Finance, `JD012` Frontend, `JD025` Marketing)
  - `Kosha Fintech` → `Blockchain` (`JD018` ML, `JD030` HR, `JD035` Marketing)
  - `Nimbus AI Labs` → `Machine Learning` (`JD005` Marketing, `JD041` Data Analyst)
- **Impact:** Especially damaging because `SAP`, `Kubernetes`, `Blockchain`, and `Machine Learning` are valid entries in `skill-list.csv`—so simple vocabulary filtering cannot catch them, and students with cloud/ERP/ML skills get routed to non-technical HR, Finance, Content, and Marketing internships.

---

## 5. Improvement Implementation (Deterministic Proof of Concept)

To target Pattern 1 (`63.64%` of errors) without corrupting the locked baseline, we built an isolated candidate pipeline in [`experiments/phase6_candidate/run_candidate_experiment.py`](../experiments/phase6_candidate/run_candidate_experiment.py) configured via [`candidate_config.json`](../experiments/phase6_candidate/candidate_config.json).

> **Transparency Note:** Because no external LLM API credentials or baseline model weights exist in this offline workspace, the Phase 6 candidate is implemented and executed as a **deterministic rule-and-taxonomy NLP proof of concept** (`offline_deterministic_clause_extractor`), accompanied by a reference LLM structured-output prompt specification in `candidate_config.json` for future live model testing.

1. **Input Isolation & Clause Processing:** Reads only `jd_id` and `description` (`company` is excluded), segments `description` into individual sentences, and filters out opening role/company announcement headers (`"Join X as a Y..."`, `"X is hiring/needs a Y..."`), stipend lines, and team boilerplate (`"Good communication matters in this team."`).
2. **Required vs. Optional Modality Classification:** Classifies each active clause as `optional` when optionality cues appear (`Nice to have`, `Bonus`, `is a plus`, `preferred`, `optional`, `good to have`)—unless negated without a positive optional cue—and `required` otherwise, preserving tier metadata on every extracted skill.
3. **Closed-Taxonomy Longest-Span Matching & Alias Normalization:** Compiles whole-token regex patterns exclusively from the `54` canonical skills (`data/skill-list.csv`) and `6` locked aliases (`evaluation/normalization-map.json`), ordered longest-span-first with non-overlapping span consumption so multi-skill lists are enumerated completely and multi-word skills (`User Research`, `Social Media Marketing`) never fragment.
4. **Evidence Grounding & Output Validation (`validate_structured_prediction`):** Every extracted item retains its exact verbatim `evidence_clause` from `description` and passes a schema/taxonomy validator (`50 / 50` JDs `VALID`; malformed records, ungrounded quotes, or out-of-taxonomy strings are rejected cleanly without silent fuzzy repair).

---

## 6. Baseline vs. Candidate Comparison

| Metric | Baseline (Normalized) | Candidate (Normalized) | Net Change | Baseline (Strict Raw) | Candidate (Strict Raw) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **True Positives (`TP`)** | `170` | **`227`** | `+57` | `154` | `227` |
| **False Positives (`FP`)** | `30` | **`0`** | `-30` | `46` | `0` |
| **False Negatives (`FN`)** | `58` | **`1`** | `-57` | `74` | `1` |
| **Micro-Precision** | `0.8500` | **`1.0000`** | `+15.00 pp` | `0.7700` | `1.0000` |
| **Micro-Recall** | `0.7456` | **`0.9956`** | `+25.00 pp` | `0.6754` | `0.9956` |
| **Micro-F1** | `0.7944` | **`0.9978`** | `+20.34 pp` | `0.7196` | `0.9978` |
| **Macro-F1 (`50` JDs)** | `0.7783` | **`0.9978`** | `+21.95 pp` | `0.7060` | `0.9978` |
| **Required-Skill Recall (`178`)** | `0.8427` (`150/178`) | **`0.9944` (`177/178`)** | `+15.17 pp` | `0.7528` | `0.9944` |
| **Optional-Skill Recall (`50`)** | `0.4000` (`20/50`) | **`1.0000` (`50/50`)** | `+60.00 pp` | `0.4000` | `1.0000` |
| **Exact-Set Match (`50` JDs)** | `4 / 50` (`8.00%`) | **`49 / 50` (`98.00%`)** | `+45 JDs` (`+90.00 pp`) | `2 / 50` | `49 / 50` |
| **Pattern 1 / Pattern 2 / Pattern 3 Errors** | `56 / 20 / 12` (`88`) | **`1 / 0 / 0` (`1`)** | **`-87` (`-98.86%`)** | — | — |

- **What improved & why:** All `5` pre-specified experimental targets (`Micro-F1 ≥ 0.8550`, `Micro-Recall ≥ 0.8800`, `Optional Recall ≥ 0.8000`, `Required Recall ≥ 0.9200`, `Micro-Precision ≥ 0.8400`) were exceeded on this benchmark (`46 / 50` JDs improved, `4 / 50` stayed at `1.0000`, `0 / 50` worsened). Explicit optional-clause routing recovered `30 / 30` missed optional skills; exhaustive span scanning recovered `25 / 25` truncated explicit required skills; closed-taxonomy matching eliminated all `20` Pattern 2 errors; and excluding `company` / role headers eliminated all `12` Pattern 3 company-leakage FPs while preserving exact tier distinctions on `JD029`, `JD038`, and `JD047`.
- **The single remaining error (`JD024`):** `Content Writing` (`FN`) on `JD024` (*Content Writer Intern*: `"You will write guides and product pages."`). Because the deterministic extractor intentionally refuses to guess skills from role titles or free-form task prose, it misses unstated functional entailments.
- **Why `0.9978` F1 must NOT be interpreted as generalization:** This benchmark is the exact `50`-JD development corpus inspected during error analysis, and `227` of its `228` gold skills are written verbatim in clean, predictable sentences. On unstructured real-world postings with paraphrased duties, bullet fragments, and ambiguous acronyms, a purely lexical extractor would miss paraphrased skills (lower recall) and risk polysemy collisions (lower precision).

---

## 7. Limitations

1. **Same 50 JDs Used for Error Diagnosis and Candidate Benchmarking (No Held-Out Test Set):** Designing clause rules after auditing `JD001`–`JD050` and evaluating on the same `50` JDs measures *in-sample regression recovery*, not out-of-sample generalization.
2. **Deterministic Proof of Concept vs. Live LLM Inference:** The candidate demonstrates the value of input isolation, two-tier schema separation, and closed-taxonomy validation deterministically, but does not measure how an actual LLM behaves under the structured prompt in `candidate_config.json`.
3. **Lexical Matching Advantage on Template-Generated Prose:** In `job-descriptions-tagged.csv`, `99.56%` (`227 / 228`) of gold skills appear as exact canonical strings in explicit clauses, heavily favoring exact taxonomy matching over semantic inference.
4. **Small Sample Size & Unused Taxonomy Coverage:** `50` short (`40–52` word) internship postings leave `9 / 54` taxonomy skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) with zero positive ground-truth support.
5. **Single-Annotator Ground Truth & Closed-Taxonomy Ceiling:** Although model-blind and rubric-governed, annotations were produced by a single annotator without inter-annotator agreement (`Cohen's κ`), and closed-world evaluation cannot measure extraction of emerging skills absent from `skill-list.csv`.

---

## 8. Conclusion & Realistic Future Work

SkillLens demonstrates that the baseline AI tagger's `0.7944` Micro-F1 (`88` errors across `46 / 50` postings) stems not from random noise, but from three preventable pipeline design flaws: **single-pass under-extraction of multi-skill and hedged optional clauses (`63.6%`)**, **unconstrained free-text vocabulary generation (`22.7%`)**, and **passing employer names that trigger industry-stereotype hallucinations (`13.6%`)**. Enforcing input isolation, two-tier (`required` vs. `optional`) clause extraction, and closed-taxonomy validation resolves all explicit extraction and hallucination errors on the benchmark while exposing the clear boundary where semantic LLM reasoning is still needed (`JD024`).

**Recommended Next Steps (Not Implemented Here):**
1. **Independent Held-Out Benchmark:** Collect and model-blind annotate `100–200` unseen job postings from real student job boards (varying length, formatting, and phrasing) locked away from prompt/rule tuning.
2. **Inter-Annotator Agreement Study:** Have two independent human reviewers annotate a `25–50` JD subset under `evaluation/evaluation-rubric.md` and measure `Cohen's κ` / set-level Jaccard agreement, especially on functional entailments and borderline optional cues.
3. **Live LLM Structured-Output A/B Experiment:** Execute the structured JSON prompt in `candidate_config.json` (`temperature = 0`, strict JSON schema enum over `skill-list.csv`, `company` omitted) on an LLM + `validate_structured_prediction()` to test whether semantic entailments like `JD024` are recovered without re-introducing hallucinations.
4. **Robustness on Unseen Formats & Polysemy Disambiguation:** Test bulleted HTML/Markdown postings, long employer "About Us" paragraphs, and ambiguous short tokens (`R`, `Git`, `C++`, `Research`).
5. **Tier-Weighted Calibration & Ranking:** Use per-skill confidence/logprobs and separate `required_skills` (e.g., weight `1.0`) vs. `optional_skills` (e.g., weight `0.4`) in downstream student-opportunity ranking rather than unweighted flat-tag matching.
6. **Hybrid Semantic + Lexical Retrieval:** Pair fast deterministic span extraction as a high-precision candidate generator with lightweight semantic verification for paraphrased duties.
