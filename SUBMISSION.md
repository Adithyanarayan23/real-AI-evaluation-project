# SkillLens: AI Job Skill Tag Evaluation

## 1. The Check
Across 50 job descriptions (`JD001`–`JD050`) and 54 allowed skills (`data/skill-list.csv`), `228` gold labels were annotated model-blind from descriptions.
- **Right (`TP`):** Maps to the 54-skill list (exact or 6 aliases) **and** is supported by the description.
- **Wrong (`FP`):** Outside the 54-skill list or unsupported by the description.
- **Missed (`FN`):** Supported allowed skill absent from normalized predictions (`"Good communication..."` boilerplate is out-of-list, never missed).
- **Synonyms:** Six 1:1 aliases normalize (`Excel`→`Microsoft Excel`, `Financial Modeling`→`Financial Modelling`, `Node`→`Node.js`, `Postgres`→`PostgreSQL`, `JS`→`JavaScript`, `ML`→`Machine Learning`); truncations (`API`≠`REST APIs`, `Social Media`≠`Social Media Marketing`) stay separate.
- **Nice-to-have skills:** Explicit optional skills (`Bonus`, `Nice to have`, `is a plus, not a must`) count in primary gold, with required vs. optional recall reported separately.

## 2. Numbers (`results/labels.csv`)

| Metric | Normalized | Strict Raw |
| :--- | :--- | :--- |
| Tags right (`TP`) | `170/200` (`85.0%`) | `154/200` (`77.0%`) |
| Tags wrong (`FP`) | `30/200` (`15.0%`) | `46/200` (`23.0%`) |
| Skills missed (`FN`) | `58/228` (`25.4%`) | `74/228` (`32.5%`) |
| Micro-F1 | `0.7944` | `0.7196` |
| Required recall | `150/178` (`84.3%`) | `134/178` (`75.3%`) |
| Optional recall | `20/50` (`40.0%`) | `20/50` (`40.0%`) |

## 3. Failure Patterns (`88` Errors: `30` Wrong, `58` Missed)
- **P1: Under-extraction & optional dropped (`56/88`, `56` FN):** Drops `30/50` optional skills (`11/15` on `"is a plus, not a must"`) and `26` required skills in multi-skill clauses. Examples: `JD010` misses `Interviewing`, `HR Operations`, `Microsoft Excel`; `JD043` misses `REST APIs`, `PostgreSQL`; `JD001` misses optional `Data Cleaning`.
- **P2: Out-of-list vocabulary & aliases (`20/88`, `18` FP, `2` FN):** Emits `16` non-list soft skills (`Leadership`, `Teamwork`, `Problem Solving`, `Communication`, `Time Management`), `2` truncations, plus `16` raw aliases (`77.0%` strict precision vs. `85.0%` normalized). Examples: `JD023` tags `Communication` and `API` (missing `REST APIs`); `JD045` tags `Social Media` (missing `Social Media Marketing`); `JD003` tags `Leadership`.
- **P3: Employer-name leakage (`12/88`, `12` FP):** Infers allowed skills from company names alone. Examples: `JD004` tags `SAP` (*Orbit Logistics*, Content Writer); `JD007` tags `Kubernetes` (*Lumen Cloud Systems*, Finance); `JD030` tags `Blockchain` (*Kosha Fintech*, HR).

## 4. First Fix & Verification
**Fix:** Use **clause-grounded two-tier structured extraction** (`required_skills` and `optional_skills` citing verbatim clauses). It comes first because **P1 causes `56/88` (`63.6%`) of errors**: an optional slot stops `"not a must"` dropping while clause-level extraction stops list truncation. **Check:** Re-run on held-out new/reworded JDs not used in design, comparing missed-skill rate (`FN/gold`) and wrong-tag rate (`FP/predicted`) before and after. The `227/228` (`TP=227, FP=0, FN=1`) candidate result is **in-sample** on these 50 JDs, **not** evidence it generalizes.

## Tools used
[FILL IN: which parts a tool wrote and what I changed]
