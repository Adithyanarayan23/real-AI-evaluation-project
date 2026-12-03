# SkillLens: AI Job Skill Tag Evaluation

## 1. The Check
Across 50 JDs (`JD001`–`JD050`) and 54 skills (`data/skill-list.csv`), `228` gold labels were annotated model-blind.
- **Right (`TP`):** In the 54-skill list (exact or 6 case-insensitive aliases) and supported by the description.
- **Wrong (`FP`):** Out-of-list or unsupported by the description.
- **Missed (`FN`):** Supported skill absent from predictions (`"Good communication..."` is out-of-list, never missed).
- **Synonyms:** Six 1:1 aliases (e.g. `Excel`→`Microsoft Excel`) normalize; truncations (`API`≠`REST APIs`) stay separate.
- **Nice-to-have:** Explicit optional skills (`Bonus`, `Nice to have`, `is a plus, not a must`) count in primary gold, with required/optional views reported separately.

## 2. Numbers (`results/labels.csv`, `results/required_only_metrics.json`)

| Metric | Primary (All Gold) | Required-Only | Strict Raw |
| :--- | :--- | :--- | :--- |
| Right (`TP`) | `170/200` (`85.0%`) | `150/180` (`83.3%`, `20` opt ignored) | `154/200` (`77.0%`) |
| Wrong (`FP`) | `30/200` (`15.0%`) | `30/180` (`16.7%`) | `46/200` (`23.0%`) |
| Missed (`FN`) | `58/228` (`25.4%`) | `28/178` (`15.7%`) | `74/228` (`32.5%`) |
| Micro-F1 / Opt recall | `0.7944` / `20/50` (`40.0%`) | `0.8380` / — | `0.7196` / `20/50` |

## 3. Failure Patterns (`88` Primary Errors: `30` Wrong, `58` Missed)
- **P1: Under-extraction (`56/88`, `56` FN):** Drops `30/50` optional (`11/15` on `"is a plus, not a must"`) and `26` required skills (`JD010`, `JD043`, `JD001`).
- **P2: Out-of-list & aliases (`20/88`, `18` FP, `2` FN):** `16` non-list soft skills (`Leadership`, `Teamwork`), `2` truncations, plus `16` raw aliases (`JD023`, `JD045`, `JD003`).
- **P3: Employer-name leakage (`12/88`, `12` FP):** Consistent with company-name inference (`SAP` `4/5` *Orbit Logistics* plus three more skills, see `results/leakage_check.csv`; `0` elsewhere; `JD004`, `JD007`, `JD030`); `company` was not ablated, so causation is unproven.

## 4. First Fix, Check & Limits
**Fix:** Clause-grounded two-tier extraction (`required_skills` + `optional_skills` citing verbatim clauses) targeting **P1 (`56/88 = 63.6%`)**. **Check:** Run on held-out reworded JDs (`data/heldout/`); target `<10%` miss rate, `<10%` wrong-tag rate, `0` JDs worse than baseline. *(In-sample regex PoC on 50 JDs: `TP=227, FP=0, FN=1` [`20/227` tier mismatches, rules `OFF`]; not generalization evidence.)* **Limits:** Single annotator (`results/rater2.csv` unfilled), template-derived JDs, causal hypotheses unproven.

## Tools used
I used Antigravity and Claude to help write the Python scripts, reports and this write-up. I personally annotated all 228 gold labels by reading each job description against the 54-skill list and the rubric in `evaluation/`. I ran every script and checked the reported numbers against the output files. A separate review of the candidate extractor found tier-labelling and overfitting problems; the fixes were applied with Antigravity, and I verified them by re-running the scripts.

My own contributions included choosing clause-grounded two-tier extraction as the first fix for Pattern 1 under-extraction, deciding to use the required-plus-optional view as the primary evaluation, and retaining the in-sample limitation rather than claiming generalisation.
