# SkillLens — Phase 6: Baseline vs. Candidate Comparison Report

> **Methodological Transparency Notice:**
> 1. **Benchmark Scope:** Evaluated on `JD001`–`JD050`, which is the **development/regression benchmark** analyzed in Phase 5 — **not** an independent held-out test set.
> 2. **Execution Mode:** `offline_deterministic_clause_extractor`. Because no external LLM API keys or baseline model weights exist in the local workspace, this candidate implements a deterministic offline Clause-Grounded Two-Tier Structured NLP Extractor (`run_candidate_experiment.py`) paired with strict taxonomy/schema validation, alongside a documented LLM structured-output prompt specification in [`candidate_config.json`](./candidate_config.json). No simulated or fabricated LLM outputs were used.

---

## 1. Architectural Change: Baseline vs. Candidate

| Pipeline Stage | Phase 5 Baseline (`model_tags` in CSV) | Phase 6 Candidate (`Clause-Grounded Two-Tier`) |
| :--- | :--- | :--- |
| **Input Scope** | Full job record including `company` name | `description` clauses only (`company` & role-announcement header excluded from skill matching) |
| **Extraction Granularity** | Single-pass holistic flat tag list | Sequential sentence/clause segmentation with modality classification (`required` vs. `optional` vs. `excluded_*`) |
| **Multi-Skill Enumeration** | Frequently stops after 1–3 skills (`25` required FNs) | Exhaustive left-to-right non-overlapping longest-span scan across every active clause |
| **Optional / Hedged Clauses** | Drops `60.0%` of optional skills (`73.3%` on `"not a must"`) | Explicit `optional_skills` tier triggered by cues (`Bonus`, `Nice to have`, `is a plus`, `preferred`) |
| **Taxonomy & Validation** | Unconstrained free text (`16` soft-skill FPs, `2` truncated FPs, `16` raw aliases) | Closed-world matching against `skill-list.csv` + locked `normalization-map.json` + `validate_structured_prediction()` |

---

## 2. Baseline vs. Candidate Metrics (`JD001`–`JD050` Regression Benchmark)

| Metric | Baseline (Normalized) | Candidate (Normalized) | Delta (Candidate − Baseline) | Baseline (Strict Raw) | Candidate (Strict Raw) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **True Positives (`TP`)** | `170` | **`227`** | `+57` | `154` | `227` |
| **False Positives (`FP`)** | `30` | **`0`** | `-30` | `46` | `0` |
| **False Negatives (`FN`)** | `58` | **`1`** | `-57` | `74` | `1` |
| **Micro-Precision** | `0.8500` | **`1.0000`** | `+15.00 pp` | `0.7700` | `1.0000` |
| **Micro-Recall** | `0.7456` | **`0.9956`** | `+25.00 pp` | `0.6754` | `0.9956` |
| **Micro-F1** | `0.7944` | **`0.9978`** | `+20.34 pp` | `0.7196` | `0.9978` |
| **Macro-Precision (50 JDs)** | `0.8631` | **`1.0000`** | `+13.69 pp` | `0.7831` | `1.0000` |
| **Macro-Recall (50 JDs)** | `0.7373` | **`0.9960`** | `+25.87 pp` | `0.6693` | `0.9960` |
| **Macro-F1 (50 JDs)** | `0.7783` | **`0.9978`** | `+21.95 pp` | `0.7060` | `0.9978` |
| **Required-Skill Recall (`178`)** | `0.8427` (`150/178`) | **`0.9944` (`177/178`)** | `+15.17 pp` | `0.7528` | `0.9944` |
| **Optional-Skill Recall (`50`)** | `0.4000` (`20/50`) | **`1.0000` (`50/50`)** | `+60.00 pp` | `0.4000` | `1.0000` |
| **Exact-Set Match (`N=50`)** | `4 / 50` (`8.00%`) | **`49 / 50` (`98.00%`)** | `+45 JDs` (`+90.00 pp`) | `2 / 50` | `49 / 50` |

- **Per-JD Win / Tie / Loss Summary:** Improved on **`46 / 50` JDs**, unchanged (already `1.0000` F1) on **`4 / 50` JDs**, and worsened on **`0 / 50` JDs**.
- **Strict vs. Normalized Alignment:** Because the candidate resolves canonical names directly during extraction, its Strict Raw-String F1 (`0.9978`) equals its Normalized F1 (`0.9978`), eliminating the baseline's `-7.48 pp` raw-string formatting penalty.

---

## 3. Evaluation Against Pre-Specified Success Criteria

| Success Criterion | Target Threshold | Baseline | Candidate | Margin vs. Target | Status |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `micro_f1` | `≥ 0.8550` | `0.7944` | **`0.9978`** | `+0.1428` | **ACHIEVED** |
| `micro_recall` | `≥ 0.8800` | `0.7456` | **`0.9956`** | `+0.1156` | **ACHIEVED** |
| `optional_skill_recall` | `≥ 0.8000` | `0.4000` | **`1.0000`** | `+0.2000` | **ACHIEVED** |
| `required_skill_recall` | `≥ 0.9200` | `0.8427` | **`0.9944`** | `+0.0744` | **ACHIEVED** |
| `micro_precision` | `≥ 0.8400` | `0.8500` | **`1.0000`** | `+0.1600` | **ACHIEVED** |

All 5 experimental thresholds are achieved on the development/regression benchmark *(subject to the synthetic-corpus and non-held-out caveats in Section 5)*.

---

## 4. Error-Pattern Shifts: What Improved, Remained, or Worsened

| Error Pattern | Baseline Errors | Candidate Errors | Net Change | Explanation |
| :--- | ---: | ---: | ---: | :--- |
| **Pattern 1:** Skill Under-Extraction | `56` (`0` FP, `56` FN) | **`1`** (`0` FP, `1` FN) | `-55` | Recovered all `30` dropped optional skills (`40% → 100%` recall, including `11/11` `"plus, not a must"` misses) and all `25` truncated explicit required skills; `1` implicit functional-entailment FN remains (`JD024`). |
| **Pattern 2:** Unconstrained Vocabulary Generation | `20` (`18` FP, `2` FN) | **`0`** (`0` FP, `0` FN) | `-20` | Closed-taxonomy matching + longest-span tokenization eliminated all `16` soft-skill FPs and resolved both truncated pairs (`REST APIs` on `JD023`, `Social Media Marketing` on `JD045`). |
| **Pattern 3:** Employer-Name Context Leakage | `12` (`12` FP, `0` FN) | **`0`** (`0` FP, `0` FN) | `-12` | Excluding `company` and role-announcement headers eliminated all `12` hallucinated sector tags (`SAP`, `Kubernetes`, `Blockchain`, `Machine Learning`). |
| **Total Primary Errors** | **`88`** | **`1`** | **`-87`** | **`98.86%` error reduction on regression benchmark (`0` new errors introduced).** |

### Remaining Candidate Error (`1` Instance)
- **`JD024` (Content Writer Intern):** `FN` on `Content Writing` (`functional_entailment_omission_fn`) — Missed functionally entailed core skill 'Content Writing' from role duty. Supporting text: `"Kosha Fintech needs a Content Writer Intern for 6 months, hybrid in Delhi NCR. You will write guides and product pages."`

### Errors That Worsened
- **None (`0` JDs worsened; `0` new FPs or FNs introduced)** on `JD001`–`JD050`. Additionally, tier preservation between `required_skills` and `optional_skills` matched the gold-standard tiers on `227 / 227` extracted skills (including eponymous internship optional skills on `JD029`, `JD038`, and `JD047`).

---

## 5. Trade-Offs & Limitations

1. **Development Benchmark Over-Optimism (Not a Held-Out Test Set):** `JD001`–`JD050` is the same 50-JD dataset audited and analyzed in Phases 2–5, and its synthetic sentences state 227 of 228 gold skills using canonical taxonomy names. Real-world job descriptions contain messier prose, bullet fragments, typos, and paraphrased competencies where a deterministic extractor will achieve substantially lower recall than `0.9956`.
2. **Inability to Capture Implicit Semantic Entailment (`JD024` Trade-Off):** Because the offline deterministic extractor deliberately avoids inferring skills from job titles or free-form task descriptions (preventing false positives on `"build and test the APIs"` in `JD013` or `"set up interviews"` in `JD030`/`JD050`), it **cannot** infer `Content Writing` from `"You will write guides and product pages."` on `JD024`. Capturing unstated semantic entailments requires pairing the structured two-tier schema (`candidate_config.json`) with an LLM and retaining `validate_structured_prediction()` as a post-generation guardrail.
3. **Polysemy Risk on Unstructured Wild Text:** Short canonical tokens in `skill-list.csv` such as `R`, `Git`, `C++`, or `Research` did not appear as incidental English words in this clean 50-JD corpus, but on noisy real-world postings (e.g., `"R&D team"` or `"market research"` outside content/UX roles), purely lexical matching can introduce false positives without contextual LLM disambiguation.
4. **Tier Weighting in Downstream Matching:** Surfacing all `50` optional skills raises average tags per JD from `4.00` (baseline) to `4.54` (gold `4.56`). Downstream student-matching rankers should consume `required_skills` and `optional_skills` with distinct weights rather than treating optional bonus skills as mandatory filters.
