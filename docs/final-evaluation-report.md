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
  3. **Candidate Employer / Industry Context Leakage (`12 / 88` errors = `13.64%`; `100%` of in-taxonomy FPs):** Unsupported canonical tech skills (`SAP`, `Kubernetes`, `Blockchain`, `Machine Learning`) cluster exclusively by employer company name (`Orbit Logistics`, `Lumen Cloud Systems`, `Kosha Fintech`, `Nimbus AI Labs`), consistent with employer-name leakage (testing causation would require a company-removal ablation).
- **Improvement Approach & Candidate Performance:** In an isolated experiment (`experiments/phase6_candidate/`), we implemented a **deterministic offline Clause-Grounded Two-Tier Extractor** (`required_skills` + `optional_skills` + `title_only_skills` with word-boundary clause-modality regexes, company-name redaction, body-over-title tier precedence, context-guarded longest-span taxonomy matching, and output validation). On the `JD001`–`JD050` in-sample benchmark, set-level errors fell from `88` to `1` both with `dataset_specific_rules` **OFF** (primary) and **ON** (**Micro-Precision = `1.0000`**, **Micro-Recall = `0.9956`**, **Micro-F1 = `0.9978`**, **Optional Recall = `1.0000`**, **Exact-Set Match = `49 / 50 = 98.00%`**; `0 / 227` internal tier mismatches in both `OFF` and `ON` after general conditional/prepositional `"bonus"` patterns resolved the `20 / 227` mismatches from earlier narrow `"bonus"` rules while keeping `"Bonus if you have used"` isolated in `dataset_specific_rules`), missing only `1` implicit functional entailment (`Content Writing` on `JD024`).
- **Known Limitations:** The benchmark is **in-sample and template-derived** (`227 / 228` gold skills appear verbatim in structured clauses), the candidate is a **regex proof of concept (not an LLM)**, and **causal explanations for the baseline's errors are hypotheses** rather than proven ablations. The `0.9978` F1 score is **not** evidence of generalization to real-world job postings.

---

## 2. Dataset & Evaluation Setup

### 2.1 Corpus & Controlled Taxonomy
- **Job Descriptions (`data/job-descriptions-tagged.csv`):** `50` uniquely identified records (`JD001`–`JD050`, `40–52` words each), balanced across `10` internship titles (`5` JDs per title: Data Analyst, Frontend Developer, Backend Developer, Content Writer, Marketing, UI/UX Design, Finance, Machine Learning, Customer Support, and HR) and `10` fictional companies. Each JD contains a role/company opening line, a core responsibility sentence, a primary required-skill sentence, an optional/preferred-skill sentence, the universal sentence `"Good communication matters in this team."`, and a stipend line.
- **Approved Skill Taxonomy (`data/skill-list.csv`):** `54` unique canonical skills (`AWS` through `Zendesk`). Nine taxonomy skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) never appear in any JD's duties or requirements (`3` of those `9`—`Blockchain`, `Kubernetes`, `SAP`—nonetheless appear as unsupported baseline predictions).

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

### Pattern 3 — Candidate Employer / Industry Context Leakage (`12 / 88` Errors = `13.64%`; `12` FP, `0` FN across `12` JDs)
- **Observed Pattern (Hypothesis):** Unsupported in-taxonomy FPs cluster exclusively by `(company, skill)` pair—consistent with company-name leakage, though confirming causation would require re-running the baseline model with the `company` field hidden—accounting for **`100%` of all in-taxonomy False Positives**:
  - `Orbit Logistics` → `SAP` (`JD004` Content Writer, `JD040` HR, `JD044` Content Writer, `JD047` Finance)
  - `Lumen Cloud Systems` → `Kubernetes` (`JD007` Finance, `JD012` Frontend, `JD025` Marketing)
  - `Kosha Fintech` → `Blockchain` (`JD018` ML, `JD030` HR, `JD035` Marketing)
  - `Nimbus AI Labs` → `Machine Learning` (`JD005` Marketing, `JD041` Data Analyst)
- **Impact:** Especially damaging because `SAP`, `Kubernetes`, `Blockchain`, and `Machine Learning` are valid entries in `skill-list.csv`—so simple vocabulary filtering cannot catch them, and students with cloud/ERP/ML skills get routed to non-technical HR, Finance, Content, and Marketing internships.

---

## 5. Improvement Implementation (Deterministic Proof of Concept)

To target Pattern 1 (`63.64%` of errors) without corrupting the locked baseline, we built an isolated candidate pipeline in [`experiments/phase6_candidate/run_candidate_experiment.py`](../experiments/phase6_candidate/run_candidate_experiment.py) configured via [`candidate_config.json`](../experiments/phase6_candidate/candidate_config.json).

> **Transparency Note:** Because no external LLM API credentials or baseline model weights exist in this offline workspace, the Phase 6 candidate is implemented and executed as a **deterministic rule-and-taxonomy NLP proof of concept** (`offline_deterministic_clause_extractor`), accompanied by a reference LLM structured-output prompt specification in `candidate_config.json` for future live model testing.

1. **Input Isolation & Body-Over-Title Precedence:** Reads `jd_id`, `title`, and `description` (`company` is excluded). Whenever a skill appears in both `title` and a body clause, the **body clause decides the tier** in all modes; a skill found only in `title` receives `tier="required"` with `basis="title_only"` and is listed separately in `title_only_skills` inside `candidate_predictions.json`. Template-specific header/cue phrases (`"Join X as..."`, `"is hiring"`, `"needs"`, `"Bonus if you have used"`, `"Good communication matters in this team."`) are isolated under `dataset_specific_rules` (`OFF` by default).
2. **Word-Boundary Modality Classification & Sub-Clause Splitting:** Splits sentences on `;`, `,`, or `but` when followed by an optional or negation cue, classifying active segments via whole-phrase word-boundary regexes (`optional` on cues like `Nice to have`, `Bonus`, `is a plus`, `preferred`; `excluded_negated` on pure negations like `No prior experience`; `required` otherwise).
3. **Context-Guarded Longest-Span Matching & Plural Handling:** Matches canonical skills, singular/plural variants (`REST API` / `REST APIs`), collocations (`postgres sql` → `PostgreSQL`), and case-insensitive aliases longest-span-first, while guarding ambiguous short tokens (`Excel`, `R`, `ML`, `JS`, `Node`, `Git`) against verb or `&`-compound collisions (`"excel at"`, `"R&D"`).
4. **Evidence Grounding & Output Validation (`validate_structured_prediction`):** Every extracted item retains its verbatim `evidence_clause` and `matched_text` and passes schema/taxonomy validation (`50 / 50` JDs `VALID`), verified by `experiments/phase6_candidate/test_extractor.py`.

---

## 6. Baseline vs. Candidate Comparison

| Metric | Baseline (Normalized) | Candidate — General (`OFF`) | Candidate — Dataset Rules (`ON`) | Net Change (General − Baseline) | Baseline (Strict Raw) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **True Positives (`TP`)** | `170` | **`227`** | `227` | `+57` | `154` |
| **False Positives (`FP`)** | `30` | **`0`** | `0` | `-30` | `46` |
| **False Negatives (`FN`)** | `58` | **`1`** | `1` | `-57` | `74` |
| **Micro-Precision** | `0.8500` | **`1.0000`** | `1.0000` | `+15.00 pp` | `0.7700` |
| **Micro-Recall** | `0.7456` | **`0.9956`** | `0.9956` | `+25.00 pp` | `0.6754` |
| **Micro-F1** | `0.7944` | **`0.9978`** | `0.9978` | `+20.34 pp` | `0.7196` |
| **Macro-F1 (`50` JDs)** | `0.7783` | **`0.9978`** | `0.9978` | `+21.95 pp` | `0.7060` |
| **Required-Skill Recall (`178`)** | `0.8427` (`150/178`) | **`0.9944` (`177/178`)** | `0.9944` (`177/178`) | `+15.17 pp` | `0.7528` |
| **Optional-Skill Recall (`50`)** | `0.4000` (`20/50`) | **`1.0000` (`50/50`)** | `1.0000` (`50/50`) | `+60.00 pp` | `0.4000` |
| **Exact-Set Match (`50` JDs)** | `4 / 50` (`8.00%`) | **`49 / 50` (`98.00%`)** | `49 / 50` (`98.00%`) | `+45 JDs` (`+90.00 pp`) | `2 / 50` |
| **Tier Mismatches Among TPs** | — | **`0 / 227`** | `0 / 227` | — | — |
| **Pattern 1 / Pattern 2 / Pattern 3 Errors** | `56 / 20 / 12` (`88`) | **`1 / 0 / 0` (`1`)** | `1 / 0 / 0` (`1`) | **`-87` (`-98.86%`)** | — |

- **What improved & how `dataset_specific_rules` (`OFF` vs. `ON`) behaves:** Set-level `TP/FP/FN` (`227/0/1`, `F1 = 0.9978`) and internal tier alignment (`0 / 227` mismatches; `optional_recall_by_tier = 1.0000`) match with `dataset_specific_rules` `OFF` (primary) and `ON`. Because body clauses always override title skills in all modes, `JD029` (`Customer Support`) and `JD038` (`Machine Learning`) match the gold `optional` tier in both modes; adding general conditional/prepositional `"bonus"` patterns (`Bonus if/for/when/to ...`) resolved the `20 / 227` optional-tier mismatches observed under earlier narrow `"bonus"` rules without relying on the dataset-specific string `"Bonus if you have used"` (which stays isolated under `dataset_specific_rules`). Out-of-sample performance remains untested until human-authored examples are provided in `data/heldout/`.
- **The single remaining error (`JD024`):** `Content Writing` (`FN`) on `JD024` (*Content Writer Intern*: `"You will write guides and product pages."`). Because the regex proof of concept matches explicit skill mentions rather than paraphrased duties, it misses unstated functional entailments.
- **Why `0.9978` F1 must NOT be interpreted as generalization:** This benchmark is the exact `50`-JD template-derived development corpus inspected during error analysis, and `227` of its `228` gold skills are written verbatim in structured sentences.

---

## 7. Known Limitations

1. **In-Sample, Template-Derived Benchmark (No Held-Out Test Set):** `JD001`–`JD050` is the same `50`-JD synthetic template dataset (`227 / 228` explicit canonical mentions) used for error diagnosis and candidate benchmarking; scores measure *in-sample regression recovery*, not out-of-sample generalization.
2. **Regex Proof of Concept (Not an LLM):** The candidate is a deterministic regex/rule proof of concept rather than live LLM inference, so it cannot infer paraphrased semantic entailments (`JD024`) and relies on heuristic sub-clause splitting.
3. **Causal Explanations for Baseline Errors Are Hypotheses:** Explanations for the baseline's failure modes (such as single-pass list truncation and employer-name context leakage) are hypotheses consistent with observed outputs; proving causation requires controlled prompt/input ablations on the original model.
4. **Small Sample Size, Single Annotator & Unused Taxonomy Coverage:** `50` short (`40–52` word) internship postings leave `9 / 54` taxonomy skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) with zero positive ground-truth support, and gold labels come from a single model-blind annotator without multi-rater `κ`.

---

## 8. Conclusion & Realistic Future Work

SkillLens shows that the baseline AI tagger's `0.7944` Micro-F1 (`88` errors across `46 / 50` postings) decomposes into three distinct failure patterns: **under-extraction of multi-skill and hedged optional clauses (`63.6%`)**, **unconstrained free-text vocabulary generation (`22.7%`)**, and **unsupported in-taxonomy predictions clustered by employer name (`13.6%`, consistent with company-name leakage)**. Enforcing input isolation, two-tier (`required` vs. `optional`) clause extraction, and closed-taxonomy validation resolves explicit extraction and vocabulary errors on the in-sample benchmark while illustrating where semantic LLM reasoning is still required (`JD024`).

**Recommended Next Steps (Not Implemented Here):**
1. **Independent Held-Out Benchmark:** Collect and model-blind annotate `100–200` unseen job postings from real student job boards (varying length, formatting, and phrasing) locked away from prompt/rule tuning.
2. **Inter-Annotator Agreement Study:** Have two independent human reviewers annotate a `25–50` JD subset under `evaluation/evaluation-rubric.md` and measure `Cohen's κ` / set-level Jaccard agreement, especially on functional entailments and borderline optional cues.
3. **Live LLM Structured-Output A/B Experiment:** Execute the structured JSON prompt in `candidate_config.json` (`temperature = 0`, strict JSON schema enum over `skill-list.csv`, `company` omitted) on an LLM + `validate_structured_prediction()` to test whether semantic entailments like `JD024` are recovered without re-introducing unsupported tags.
4. **Robustness on Unseen Formats & Polysemy Disambiguation:** Test bulleted HTML/Markdown postings, long employer "About Us" paragraphs, and ambiguous short tokens (`R`, `Git`, `C++`, `Research`).
5. **Tier-Weighted Calibration & Ranking:** Use per-skill confidence/logprobs and separate `required_skills` (e.g., weight `1.0`) vs. `optional_skills` (e.g., weight `0.4`) in downstream student-opportunity ranking rather than unweighted flat-tag matching.
6. **Hybrid Semantic + Lexical Retrieval:** Pair fast deterministic span extraction as a high-precision candidate generator with lightweight semantic verification for paraphrased duties.
