# SkillLens: AI Job Skill Tag Evaluation

## 1. The Check
Across 50 JDs (`JD001`–`JD050`) and 54 skills (`data/skill-list.csv`), `228` gold labels were manually annotated model-blind.
- **Right (`TP`):** In the 54-skill list (exact or 6 case-insensitive aliases) & JD-supported.
- **Wrong (`FP`):** Out-of-list or JD-unsupported.
- **Missed (`FN`):** Supported skill absent from predictions (`"Good communication..."` out-of-list, never missed).
- **Synonyms:** 6 aliases (`Excel`→`Microsoft Excel`) normalize 1:1; truncations (`API`≠`REST APIs`) stay separate.
- **Optional:** Explicit cues (`Bonus`, `Nice to have`, `is a plus, not a must`) count in primary gold; required/optional views reported separately.

## 2. Numbers (`results/labels.csv`, `results/required_only_metrics.json`)

| Metric | Primary (All Gold) | Required-Only | Strict Raw |
| :--- | :--- | :--- | :--- |
| Right (`TP`) | `170/200` (`85.0%`) | `150/180` (`83.3%`, `20` opt ignored) | `154/200` (`77.0%`) |
| Wrong (`FP`) | `30/200` (`15.0%`) | `30/180` (`16.7%`) | `46/200` (`23.0%`) |
| Missed (`FN`) | `58/228` (`25.4%`) | `28/178` (`15.7%`) | `74/228` (`32.5%`) |
| Micro-F1 / Opt recall | `0.7944` / `20/50` (`40.0%`) | `0.8380` / — | `0.7196` / `20/50` |

## 3. Failure Patterns (`88` Errors: `30` Wrong, `58` Missed)
- **P1: Under-extraction (`56/88`, `56` FN):** Drops `30/50` optional (`11/15` `"is a plus, not a must"`) & `26` required skills (`JD010`, `JD043`, `JD001`).
- **P2: Out-of-list & aliases (`20/88`, `18` FP, `2` FN):** `16` non-list soft skills (`Leadership`, `Teamwork`), `2` truncations, `16` raw aliases (`JD023`, `JD045`, `JD003`).
- **P3: Employer leakage (`12/88`, `12` FP):** Consistent with company-name inference (`SAP` `4/5` *Orbit Logistics* + 3 skills, `results/leakage_check.csv`; `0` elsewhere; `JD004`, `JD007`, `JD030`); `company` unablated, causation unproven.

## 4. First Fix, Check & Limits
**Fix:** Clause-grounded two-tier extraction (`required_skills`+`optional_skills` citing verbatim clauses) for **P1 (`56/88=63.6%`)**. **In-sample regex PoC (not LLM):** `TP=227, FP=0, FN=1` (`0/227` tier mismatches in general `OFF` & dataset-rules `ON` after general `"Bonus if/for/when/to"` rules resolved `20/227` prior `OFF` mismatches; not generalization evidence). **Held-out (untested):** Run `data/heldout/` once manually labeled (`<10%` miss/wrong rates, `0` JDs worse). **Limits:** Single annotator (`results/rater2-blank.csv` unfilled), template JDs, unproven causation.

### Tools used

I used Antigravity and Claude to help write the Python scripts, reports and this write-up. I personally annotated all 228 gold labels by reading each job description against the 54-skill list and the rubric in `evaluation/`. I ran every script and checked the reported numbers against the output files. A separate review of the candidate extractor found tier-labelling and overfitting problems; the fixes were applied with Antigravity, and I verified them by re-running the scripts.

My own contributions included choosing clause-grounded two-tier extraction as the first fix for Pattern 1 under-extraction, deciding to use the required-plus-optional view as the primary evaluation, and retaining the in-sample limitation rather than claiming generalisation.
