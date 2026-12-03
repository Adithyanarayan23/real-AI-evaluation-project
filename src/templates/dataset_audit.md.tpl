# SkillLens — Phase 2: Read-Only Dataset Audit Report

> **Scope Notice:** Generated deterministically by [`src/audit_datasets.py`](../src/audit_datasets.py). All findings are descriptive, read-only observations. No source files were modified, no ground-truth labels were assigned, and no model tags were judged correct or incorrect.

## 1. File Integrity & Dataset Structure
$file_integrity_table

**`data/job-descriptions-tagged.csv` columns**
$jd_types

**`data/skill-list.csv` columns**
$sk_types

## 2. Job Description Dataset Quality (`job-descriptions-tagged.csv`)
- **Total job descriptions:** `$total_jds` (`$jd_id_range`)
- **Uniqueness & duplicates:** `$unique_jd_ids` unique `jd_id`s (`$dup_id_count` duplicate IDs, `$dup_rows` duplicate rows, `$dup_descs` duplicate descriptions)
- **Missing or blank values per column:** $missing_by_col
- **Malformed or unusually short descriptions:** `$short_jd_count`
- **Description length:** `$char_min–$char_max` chars (mean `$char_mean`); `$word_min–$word_max` words (mean `$word_mean`)
- **Role & company coverage:** `$title_count` internship titles across `$company_count` companies
- **Recurring prose clauses across all `$total_jds` JDs:**
  - Primary skill clauses: $req_clauses
  - Optional/bonus skill clauses: $opt_clauses
  - Shared sentence `"Good communication matters in this team."` in `$comm_count/$total_jds` JDs

## 3. Model Tag Analysis (`model_tags`)
- **Delimiter consistency:** `$is_consistent` (`$delim_issue_count` delimiter issues; `$within_jd_dup_count` within-JD duplicate tags)
- **Tag totals:** `$total_tag_instances` total predicted tag instances across `$unique_tag_strings` unique tag strings
- **Predicted tags per JD:** min `$min_tags` ($min_jds), max `$max_tags` ($max_jds), mean `$mean_tags`, median `$median_tags`
- **Distribution (`tag_count: jd_count`):** $tag_dist
- **Formatting checks:** `$extra_space_count` extra-space tags, `$lower_init_count` lowercase-initial tags, `$case_coll_count` case collisions; punctuated tags: $punct_tags

### Tag Frequencies (All `$unique_tag_strings` Unique Predicted Strings)
| Count | Unique Strings | Predicted Tags |
| ---: | ---: | :--- |
$freq_table

### Competing Surface Variants Within `model_tags`
$competing_variants

## 4. Approved Skill List Audit (`skill-list.csv`)
- **Approved skill column:** `$skill_col` | **Total skills:** `$total_skills` (`$unique_skills` unique)
- **Duplicates, blanks & spacing:** `$dup_skill_count` exact duplicates, `$ci_dup_count` case-insensitive duplicates, `$blank_count` blanks, `$spacing_count` spacing anomalies
- **Ordering & conventions:** ASCII-sorted = `$is_sorted`; punctuated skills: $punct_skills; British spelling: $uk_skills; lexical neighbor pairs: $neighbor_pairs
- **Approved skills never appearing verbatim in any JD description (`$never_in_prose_count`):** $never_in_prose_list

## 5. Vocabulary Comparison (`model_tags` vs. `skill-list.csv`)
| Comparison Category | Unique Strings | Tag Instances | Share of `$total_tag_instances` Instances |
| :--- | ---: | ---: | ---: |
| Exact taxonomy matches | $exact_unique | $exact_inst | $exact_pct% |
| Non-exact predicted strings | $non_exact_unique | $non_exact_inst | $non_exact_pct% |
| Approved skills never predicted | $unpred_count | 0 | — |

### 5.1 Non-Exact Predicted Tags With Alias / Spelling Candidates (`$alias_cand_unique` Strings, `$alias_cand_inst` Instances)
| Predicted Tag | Count | JDs | Candidate Approved Skill | Relationship |
| :--- | ---: | :--- | :--- | :--- |
$alias_table

### 5.2 Out-of-Vocabulary Soft-Skill Tags With No Lexical Match (`$oov_unique` Strings, `$oov_inst` Instances)
| Predicted Tag | Count | JDs | Preliminary Observation |
| :--- | ---: | :--- | :--- |
$oov_table

### 5.3 Approved Skills Not Observed Among Predictions (`$unpred_count` Skills)
| Approved Skill | Predicted Count | Verbatim JD Mentions | Preliminary Note |
| :--- | ---: | ---: | :--- |
$unpred_table

## 6. Limitations & Dataset Readiness Conclusion
1. **Audit Scope Limitation:** String matching measures taxonomy alignment only, not factual correctness for individual job descriptions.
2. **Questions Deferred to Phase 3 Methodology:** Labeling guidelines define how optional/bonus skills are treated relative to required skills and how strict exact-match scoring vs. alias-normalized scoring is reported.
3. **Readiness Conclusion:** Both `data/job-descriptions-tagged.csv` (`$total_jds` valid, unique records) and `data/skill-list.csv` (`$unique_skills` unique canonical skills) are clean, intact, and ready for evaluation.
