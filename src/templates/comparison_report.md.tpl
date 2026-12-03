# SkillLens — Phase 6: Baseline vs. Candidate Comparison Report

> **Known Limitations & Transparency Notice:**
> 1. **In-Sample Template-Derived Benchmark:** `JD001`–`JD050` is the same `$n_jds`-JD dataset analyzed in Phase 5 — **not** an independent held-out test set.
> 2. **Regex Proof of Concept (Not an LLM):** `$execution_mode` is a deterministic regex/rule proof of concept paired with schema validation (`validate_structured_prediction`), not live LLM inference.
> 3. **Hypotheses on Baseline Errors:** Explanations for the baseline tagger's errors (such as employer-name leakage or multi-skill list truncation) are hypotheses consistent with observed outputs rather than proven causal ablations.

---

## 1. Baseline vs. Candidate Metrics (`JD001`–`JD050` In-Sample Benchmark)

Primary candidate numbers below use **general rules only (`dataset_specific_rules` OFF)**; the next column shows the candidate with `dataset_specific_rules` ON.

$comparison_metrics_table

- **Per-JD Win / Tie / Loss Summary (General Rules `OFF`):** Improved on **`$jds_improved / $n_jds` JDs**, unchanged on **`$jds_unchanged / $n_jds` JDs**, and worsened on **`$jds_worsened / $n_jds` JDs** (`cand_strict` F1 = `$cand_strict_f1`).
- **Effect of `dataset_specific_rules` (`OFF` vs. `ON`):** Set-level `TP/FP/FN` (`$cand_tp/$cand_fp/$cand_fn` vs. `$ds_tp/$ds_fp/$ds_fn`) and Micro-F1 (`$cand_f1` vs. `$ds_f1`) are shown above, while internal tier mismatches among TPs are **`$gen_tier_mismatches` (`OFF`) vs. `$ds_tier_mismatches` (`ON`)** (earlier general rules missed conditional/prepositional `"Bonus if/for/when/to ..."` clauses on `20` JDs until general `"bonus"` complement patterns were added alongside body-over-title precedence; template-specific strings like `"Bonus if you have used"` and synthetic opening announcements remain isolated inside `dataset_specific_rules`, and both modes are still evaluated in-sample on `JD001`–`JD050`).

---

## 2. Evaluation Against Pre-Specified Success Criteria (General Rules `OFF`)

| Success Criterion | Target Threshold | Baseline | Candidate (General `OFF`) | Margin vs. Target | Status |
| :--- | ---: | ---: | ---: | ---: | :--- |
$criteria_rows

---

## 3. Error-Pattern Shifts (General Rules `OFF`)

| Error Pattern | Baseline Errors | Candidate Errors | Net Change |
| :--- | ---: | ---: | ---: |
| **Pattern 1:** Skill Under-Extraction | `$base_p1` | **`$cand_p1`** | `$delta_p1` |
| **Pattern 2:** Unconstrained Vocabulary Generation | `$base_p2` | **`$cand_p2`** | `$delta_p2` |
| **Pattern 3:** Candidate Employer-Name Leakage | `$base_p3` | **`$cand_p3`** | `$delta_p3` |
| **Total Primary Errors** | **`$base_total_err`** | **`$cand_total_err`** | **`$delta_total_err`** |

### Remaining Candidate Errors (`$rem_err_count`)
$rem_err_lines

---

## 4. Known Limitations

1. **In-Sample Template-Derived Benchmark:** `JD001`–`JD050` is the same `$n_jds`-JD dataset used to diagnose errors, and `$explicit_gold_count` of its `$total_gold` gold skills appear as explicit canonical strings in template clauses. High in-sample scores do **not** prove generalization to real job postings.
2. **Regex Proof of Concept vs. Semantic Entailment:** Because the deterministic extractor matches explicit skill tokens and plurals rather than inferring meaning from paraphrased duties, it misses implicit functional entailments (`$rem_err_count` remaining FN).
3. **Sub-Clause Tiering Heuristic:** Mixed required/optional sentences are split on `;`, `,`, or `but` when followed by an optional or negation cue; deeply nested clauses in wild prose can still misassign tiers without syntactic parsing or an LLM.
