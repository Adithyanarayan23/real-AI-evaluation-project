## $s1_num. Error Distribution Overview

Across all `$n_jds` job descriptions under the locked Phase 3 normalized evaluation policy (`TP = $tp`, `FP = $fp`, `FN = $fn`), the model produces **`$total_errors` total error instances** (`$fp` False Positives and `$fn` False Negatives). Every error maps into one of **three mutually exclusive failure patterns**:

$pattern_overview_table

*(Note: In Strict Raw-String evaluation without alias normalization, `$rescued_count` additional predictions across `$rescued_jd_count` JDs—$rescued_breakdown—fail exact string matching, adding `$strict_extra_fp` FPs and `$strict_extra_fn` FNs and lowering Micro-F1 from `$norm_f1` to `$strict_f1`.)*

---

## $s2_num. Detailed Breakdown of the Three Error Patterns

### Pattern 1 — Skill Under-Extraction: Multi-Skill List Truncation & Optional-Clause Dropping
- **Magnitude:** **`$p1_total` error instances** (`$p1_fp` FP, `$p1_fn` FN) — **`$p1_share_all%` of all model errors** and **`$p1_share_fn%` of all False Negatives**, affecting **`$p1_jds` of `$n_jds` JDs**.
- **Observed Mechanism (Hypothesis):** Single-pass flat tag generation is consistent with two extraction omissions (confirming the exact generation dynamics would require prompt/decoding ablations on the original model):
  1. **Hedged / Optional Clause Dropping (`$opt_fn_count` FNs; Optional-Skill Recall = `$opt_recall_pct%`):** The model omits `$opt_miss_pct%` (`$opt_fn_count / $opt_total`) of explicitly stated preferred/bonus skills: $opt_cue_miss_summary.
  2. **Coordinated Required-List Truncation (`$req_trunc_fn_count` FNs across `$req_trunc_jd_count` JDs) & Implicit Duty Miss (`$entail_fn_count` FN):** Multi-skill required sentences frequently lose trailing skills, alongside `$entail_fn_count` functional-entailment miss ($entail_fn_jds).
- **Data-Derived JD Examples:**
$p1_examples_md
- **Performance Impact:** Caps corpus Micro-Recall at `$norm_recall` (`$norm_recall_pct%`). Missing `$p1_fn` valid job skills hides relevant opportunities from students holding those skills.

---

### Pattern 2 — Unconstrained Vocabulary Generation: Out-of-Taxonomy Soft Skills & Non-Canonical Drift
- **Magnitude:** **`$p2_total` primary error instances** (`$p2_fp` FP, `$p2_fn` paired FN) — **`$p2_share_all%` of all primary errors** and **`$p2_share_fp%` of all False Positives**, affecting **`$p2_jds` of `$n_jds` JDs** (plus `$rescued_count` raw-string alias mismatches rescued by normalization).
- **Observed Mechanism (Hypothesis):** Predictions include free-text terms outside `data/skill-list.csv`, consistent with unconstrained decoding without a closed vocabulary allowlist:
  1. **Generic Out-of-Taxonomy Labels (`$soft_fp_count` FPs):** Emits $soft_fp_breakdown, none of which exist in the `$n_taxonomy`-skill taxonomy.
  2. **Overly Broad Truncated Labels (`$trunc_fp_count` FPs + `$trunc_fn_count` FNs):** $trunc_pairs_summary.
  3. **Unnormalized Alias Drift (`$rescued_count` instances rescued in Primary View):** Emits $rescued_breakdown instead of canonical taxonomy strings.
- **Data-Derived JD Examples:**
$p2_examples_md
- **Performance Impact:** Accounts for `$p2_share_fp%` of all False Positives (`$p2_fp / $fp`), and without post-hoc alias normalization reduces Strict Raw-String F1 by `$f1_norm_strict_diff_pp` percentage points (`$norm_f1 -> $strict_f1`).

---

### Pattern 3 — Candidate Employer-Name / Industry Context Leakage (Unsupported In-Taxonomy Skills)
- **Magnitude:** **`$p3_total` error instances** (`$p3_fp` FP, `$p3_fn` FN) — **`$p3_share_all%` of all primary errors**, **`$p3_share_fp%` of all False Positives**, and **`$in_tax_fp_share_pct%` of all in-taxonomy False Positives**, affecting **`$p3_jds` of `$n_jds` JDs**.
- **Observed Pattern (Hypothesis):** Unsupported in-taxonomy FPs cluster by `(company, skill)` pair. This pattern is **consistent with company-name leakage**, but **the baseline model was not re-run with the company field hidden**, so causation is unproven; testing it would need an ablation that removes or swaps `company`. Per-skill concentration counts are in `results/leakage_check.csv`. Recurring pairs (`>= 2` occurrences) derived from the data:
$leakage_pairs_md
- **Data-Derived JD Examples:**
$p3_examples_md
- **Performance Impact:** Because these predicted tags belong to `skill-list.csv`, an allowlist filter alone cannot catch them without checking textual support in the job description.

---

## $s3_num. Single Proposed Evidence-Based Improvement

### Target Problem
**Pattern 1 — Skill Under-Extraction (`$p1_total / $total_errors = $p1_share_all%` of all primary errors; Micro-Recall = `$norm_recall`; Optional-Skill Recall = `$opt_recall`, alongside `$req_trunc_fn_count` dropped explicit required skills).**

### Proposed Change: Clause-Grounded Two-Tier Structured Extraction (`required_skills` + `optional_skills`)
Replace flat semicolon tag generation with a **structured JSON extraction schema** that separates extraction into `required_skills` and `optional_skills`, requiring each item to cite a verbatim supporting clause from the job description before unioning `required_skills ∪ optional_skills`:
1. Scan every requirement clause sequentially and extract all skills in coordinated lists into `required_skills`.
2. Route preferred/hedged clauses (`Bonus`, `Nice to have`, `is a plus, not a must`) into `optional_skills` instead of dropping them.

### Why This Change Should Help
- **Addresses optional/hedged omissions:** Dedicated `optional_skills` slots target the `$opt_miss_pct%` (`$opt_fn_count / $opt_total`) optional-skill miss rate.
- **Addresses multi-skill list omissions:** Per-clause evidence grounding targets the `$req_trunc_fn_count` explicit required-skill omissions across `$req_trunc_jd_count` JDs ($req_trunc_sample_jds).

### Potential Trade-Offs
1. **Over-extraction risk:** Exhaustive recall prompts can extract generic nouns unless constrained by closed-taxonomy validation.
2. **Higher output token budget:** Structured JSON with evidence clauses uses more output tokens than a flat tag string.
3. **Downstream tier weighting:** Recovering optional skills raises average tags per JD toward the gold mean (`$gold_mean_per_jd` vs. baseline `$pred_mean_per_jd`); downstream rankers should weight `optional_skills` below `required_skills`.

### Concrete Evaluation Test & Target Criteria
1. Evaluate on a **held-out benchmark** of unseen or reworded JDs annotated model-blind under the locked rubric, comparing Control (flat tags) vs. Treatment (two-tier clause-grounded JSON) at `temperature = 0`.
2. **Targets:** Micro-F1 >= `0.8550` (vs. `$norm_f1` baseline), Micro-Recall >= `0.8800` (vs. `$norm_recall`), Optional-Skill Recall >= `0.8000` (vs. `$opt_recall`), Required-Skill Recall >= `0.9200` (vs. `$req_recall`), and Micro-Precision >= `0.8400` (vs. `$norm_precision`).
