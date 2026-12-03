# SkillLens: AI Job Skill Tag Evaluation

## 1. The Check
Across 50 job descriptions (`JD001`–`JD050`) and 54 allowed skills (`data/skill-list.csv`), `228` gold labels were annotated model-blind from descriptions.
- **Right (`TP`):** Maps to the 54-skill list (exact or 6 case-insensitive aliases) **and** is supported by the description.
- **Wrong (`FP`):** Outside the 54-skill list or unsupported by the description.
- **Missed (`FN`):** Supported allowed skill absent from normalized predictions (`"Good communication..."` is out-of-list, never missed).
- **Synonyms:** Six 1:1 aliases normalize (`Excel`→`Microsoft Excel`, `Financial Modeling`→`Financial Modelling`, `Node`→`Node.js`, `Postgres`→`PostgreSQL`, `JS`→`JavaScript`, `ML`→`Machine Learning`); truncations (`API`≠`REST APIs`, `Social Media`≠`Social Media Marketing`) stay separate.
- **Nice-to-have skills:** Explicit optional skills (`Bonus`, `Nice to have`, `is a plus, not a must`) count in primary gold, with required vs. optional views reported separately.

## 2. Numbers (`results/labels.csv`, `results/required_only_metrics.json`)

| Metric | Primary (All Gold) | Required-Only View | Strict Raw |
| :--- | :--- | :--- | :--- |
| Tags right (`TP`) | `170/200` (`85.0%`) | `150/180` (`83.3%`, `20` opt ignored) | `154/200` (`77.0%`) |
| Tags wrong (`FP`) | `30/200` (`15.0%`) | `30/180` (`16.7%`) | `46/200` (`23.0%`) |
| Skills missed (`FN`) | `58/228` (`25.4%`) | `28/178` (`15.7%`) | `74/228` (`32.5%`) |
| Micro-F1 / Opt recall | `0.7944` / `20/50` (`40.0%`) | `0.8380` / — | `0.7196` / `20/50` |

Both views are shown because optional cues are genuine student-matching signals, while isolating required skills (`15.7%` vs. `25.4%` miss rate) separates core requirement misses from bonus-skill drops.

## 3. Failure Patterns (`88` Primary Errors: `30` Wrong, `58` Missed)
- **P1: Under-extraction & optional dropped (`56/88`, `56` FN):** Drops `30/50` optional skills (`11/15` on `"is a plus, not a must"`) and `26` required skills (`JD010`, `JD043`, `JD001`).
- **P2: Out-of-list vocabulary & aliases (`20/88`, `18` FP, `2` FN):** Emits `16` non-list soft skills (`Leadership`, `Teamwork`, `Problem Solving`, `Communication`, `Time Management`), `2` truncations, plus `16` raw aliases (`JD023`, `JD045`, `JD003`).
- **P3: Employer-name leakage (`12/88`, `12` FP):** Consistent with inference from company names: each leaked skill appears unsupported only on one company's JDs (`SAP` `4/5` *Orbit Logistics*, `Kubernetes` `3/4` *Lumen Cloud Systems*, `Blockchain` `3/5` *Kosha Fintech*, `Machine Learning` `2/2` *Nimbus AI Labs*; `0` elsewhere; `JD004`, `JD007`, `JD030`); the model was not re-run with `company` hidden, so causation is unproven.

## 4. First Fix, Check & Limits
**Fix:** Add **clause-grounded two-tier extraction** (`required_skills` + `optional_skills` citing verbatim clauses), targeting **P1 (`56/88 = 63.6%` of errors)**. **Check:** Evaluate on held-out reworded JDs (`data/heldout/`); target `<10%` missed-skill rate, `<10%` wrong-tag rate, and `0` JDs worse than baseline. *(In-sample regex PoC on these 50 JDs: `TP=227, FP=0, FN=1` [`20/227` tier mismatches with template cues `OFF`]; not generalization evidence.)* **Limits:** Single annotator (`results/rater2.csv` not yet filled), template-derived JDs, causal hypotheses unproven.

## Tools used
I used AI coding assistants (Antigravity and Claude) as supporting tools during the development of Python scripts, report drafting and documentation. I independently ran the scripts, verified the reported metrics against the generated output files, and reviewed the implementation to ensure consistency with the evaluation methodology.

The gold-standard annotations were [state exactly how they were created and the source used]. I also conducted a separate review of the candidate extractor, which highlighted issues relating to tier labelling and potential overfitting. I addressed these issues and revised the implementation accordingly.

My personal contributions included [specify the rubric decisions, methodological choices, evaluation logic and revisions you personally made].

The candidate extraction results should be interpreted as an in-sample, regex-based proof of concept rather than the output of an LLM-based extraction system. The results demonstrate an initial evaluation approach and should not be interpreted as evidence of generalisation to unseen data.
