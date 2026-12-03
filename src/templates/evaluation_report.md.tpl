# SkillLens — Phase 5: Model Evaluation & Error Analysis Report

> **Scope & Provenance:** Generated deterministically by [`src/evaluate_model.py`](../src/evaluate_model.py) comparing `data/job-descriptions-tagged.csv` against the Phase 4 model-blind gold standard (`data/gold-standard-annotations.json`) under the locked Phase 3 rubric (`evaluation/evaluation-rubric.md`) and alias policy (`evaluation/normalization-map.json`). No source files, rubrics, or annotations were modified.

---

## 1. Executive Summary & Headline Metrics

Across **`$n_jds` job descriptions** (`$total_preds` normalized predicted tag instances vs. `$total_gold` gold skill annotations across `$n_taxonomy` allowed taxonomy skills), the AI skill-tagging model achieves a **Primary Corpus Micro-F1 of `$norm_f1` (`$norm_f1_pct%`)**, with **Micro-Precision = `$norm_precision` (`$norm_precision_pct%`)** and **Micro-Recall = `$norm_recall` (`$norm_recall_pct%`)**.

$headline_metrics_table

*(True Negatives across unused taxonomy entries per JD are excluded from headline reporting so sparse multi-label non-occurrences do not inflate accuracy.)*

---

## 2. Supplemental Metric Findings & Methodology Notes

### 2.1 Required vs. Optional Recall Stratification
Under normalized scoring, the model recovers **`$req_recall_pct%` (`$req_hits / $req_total`)** of required skills, compared with **`$opt_recall_pct%` (`$opt_hits / $opt_total`)** of explicitly stated optional skills:

| Optional Cue Phrasing in JD | Recovered (`TP`) | Gold Total | Optional-Skill Recall |
| :--- | ---: | ---: | ---: |
$cue_rows

### 2.2 Strict Raw-String Conformance vs. Normalized Semantic Scoring
- **Alias rescues (`$alias_count` configured aliases):** Normalized scoring (`Micro-F1 = $norm_f1`) credits unambiguous surface aliases ($rescued_breakdown — `$rescued_count` tag instances across `$rescued_jd_count` JDs).
- **Impact without normalization:** Without alias normalization, those `$rescued_count` predictions become simultaneous FPs and FNs, lowering **Micro-F1 by `$f1_norm_strict_diff_pp` percentage points (`$norm_f1 -> $strict_f1`)** and changing **Exact-Set Match Accuracy from `$norm_exact_pct%` (`$norm_exact_jds`) to `$strict_exact_pct%` (`$strict_exact_jds`)**.

### 2.3 Zero-Denominator Handling
Per Rubric Section 4.3, `safe_prf()` defines `(P=1, R=1, F1=1)` when both predicted and gold sets are empty, `(P=0, R=0, F1=0)` when one set is empty, and `F1 = 0.0` when `TP = 0`. Across all `$n_jds` JDs:
- JDs with `0` predicted tags: `$zero_pred_jds` (`min = $min_pred_count` on $min_pred_jds).
- JDs with `0` gold skills: `$zero_gold_jds` (`min = $min_gold_count` gold skills).
- JDs with `TP = 0`: `$norm_zero_tp` in Normalized mode and `$strict_zero_tp` in Strict Raw-String mode.

---

$embedded_error_sections

---

## 6. Known Limitations & Reproducibility Verification

### Known Limitations
1. **In-Sample Template-Derived Benchmark (`$n_jds` JDs):** All `$n_jds` job descriptions (`$min_words–$max_words` words) follow structured internship templates across `$n_titles` role titles. Performance on this corpus does not establish generalization to messy real-world job postings.
2. **Causal Explanations Are Hypotheses:** Explanations for baseline error patterns (such as single-pass list truncation or employer-name leakage) are hypotheses consistent with observed predictions; proving causation would require controlled prompt/input ablations on the original model.
3. **Unused Taxonomy Slice:** `$unused_skill_count` of the `$n_taxonomy` approved skills ($unused_skills_list) have zero ground-truth positives in this sample (`$unused_fp_count` appear as unsupported FPs; `$unused_never_count` never appear).
4. **Single-Annotator Ground Truth & Flat Output Format:** Ground-truth annotations come from a single model-blind annotator, and primary set matching weights required and optional skills equally.

### Input Integrity Fingerprints (Line-Ending-Normalized SHA-256 Verified Before & After Run)
$input_hash_bullets
