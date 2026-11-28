# SkillLens — Phase 4: Independent Ground-Truth Annotation Log

> **Phase Status:** Phase 4 Complete (Model-Blind Ground-Truth Dataset Created & Validated). All 50 job descriptions (`JD001`–`JD050`) have been independently annotated following [`evaluation/evaluation-rubric.md`](./evaluation-rubric.md) without consulting or comparing against `model_tags`. No evaluation metrics (Precision, Recall, F1) have been computed yet.

---

## 1. Annotation Methodology Executed

1. **Strict Model-Blind Extraction:** Only `jd_id`, `title`, and `description` from `data/job-descriptions-tagged.csv`, alongside the 54 canonical skills in `data/skill-list.csv`, were inspected during labeling. The `model_tags` column was completely excluded from the annotation workflow and validation script (`src/validate_annotations.py`).
2. **Clause-by-Clause Review (`JD001`–`JD050`):**
   - **Source Gate Filtering (Rubric Section 3.6 Rules 3 & 4):** Employer names (`Nimbus AI Labs`, `Lumen Cloud Systems`, `Kosha Fintech`, `Orbit Logistics`, etc.) and the universal boilerplate sentence `"Good communication matters in this team."` (present in all 50/50 JDs) were systematically excluded from ground truth.
   - **Primary Requirement Clauses (`tier = required`, `basis = explicit`):** Skills stated in `"You will use ... every day."` (19 JDs), `"We need someone who knows ..."` (14 JDs), `"Required: ..."` (10 JDs), and `"You must be comfortable with ..."` (7 JDs) were mapped to exact entries in `data/skill-list.csv`.
   - **Preferred / Optional Clauses (`tier = optional`, `basis = explicit`):** Skills stated in `"Bonus if you have used ..."` (20 JDs), `"Nice to have: ..."` (15 JDs), and `"... is a plus, not a must."` (15 JDs) were mapped to exact entries in `data/skill-list.csv` with `requirement_tier = "optional"`.
   - **Functional Entailment Check (Rubric Section 3.1 & Section 3.6 Rule 2):** Each JD's role title and core task sentence were checked against the strict entailment criterion (include an unlisted taxonomy skill *only* if performing the stated duty literally and unavoidably requires that exact canonical skill).

---

## 2. Corpus-Level Ground-Truth Summary

| Statistic | Value | Notes |
| :--- | ---: | :--- |
| **Total JDs Annotated** | `50` | `JD001` through `JD050` (100% coverage) |
| **Total Gold Skill Annotations** | `228` | Mean `4.56` per JD (min `4`, max `6`: `4` skills on 28 JDs, `5` skills on 16 JDs, `6` skills on 6 JDs) |
| **Required Skill Annotations** | `178` | `177` explicit + `1` functional entailment (`JD024`) |
| **Optional Skill Annotations** | `50` | Exactly `1` explicit optional/bonus/nice-to-have skill per JD |
| **Unique Canonical Skills Used** | `45` / `54` | `9` approved skills have zero support in this 50-JD corpus: `AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP` |
| **Role-Specific Out-of-Taxonomy Observations** | `0` | All role-specific competencies map to `skill-list.csv`; universal `"Good communication matters in this team."` boilerplate excluded at Source Gate |
| **JDs With Explicit Decision Notes** | `9` | `JD012`, `JD013`, `JD024`, `JD029`, `JD030`, `JD033`, `JD038`, `JD047`, `JD050` |

---

## 3. Key Adjudications & Borderline Decisions Logged

All borderline cases were resolved deterministically under the locked Phase 3 rubric (0 unresolved ambiguities remain, though the items below are highlighted for reviewer transparency):

1. **Functional Entailment Included (`JD024` — `Content Writer Intern`):**
   - *Text:* `"Kosha Fintech needs a Content Writer Intern for 6 months, hybrid in Delhi NCR. You will write guides and product pages. We need someone who knows WordPress, Copy Editing and SEO. Research is a plus, not a must."`
   - *Decision:* Annotated `Content Writing` (`required`, `functional_entailment`) in addition to `WordPress`, `Copy Editing`, `SEO` (`required`, `explicit`), and `Research` (`optional`, `explicit`), per Rubric Section 3.1 & Section 3.6 Rule 2 (writing guides and product pages as a Content Writer Intern directly and unavoidably entails `Content Writing`).
2. **Broad Task Phrases Excluded (`JD012`, `JD013`, and all multi-tool task overviews):**
   - *`JD013` (`Backend Developer Intern`):* `"You will build and test the APIs behind the app."` uses generic `"APIs"`, whereas `skill-list.csv` specifies `REST APIs`. Per Rubric Section 3.6 Rule 1, `REST APIs` was **not** inferred (unlike `JD003`, `JD023`, `JD033`, `JD043`, where `REST APIs` is explicitly named).
   - *`JD012` (`Frontend Developer Intern`):* Lists `CSS`, `TypeScript`, `Git` (`required`) and `HTML` (`optional`) alongside `"You will build screens for the customer app."` Per Rubric Sections 3.4 & 3.6 Rule 1, neither `JavaScript` nor `React` was inferred without explicit mention.
3. **Explicit Optional Tier Preserved on Eponymous / Domain Skills (`JD029`, `JD038`, `JD047`) & HR Scheduling (`JD030`, `JD050`):**
   - In `JD029` (`"Nice to have: Customer Support."`), `JD038` (`"Bonus if you have used Machine Learning."`), and `JD047` (`"Nice to have: Accounting."`), prior experience in the domain skill is explicitly placed in the optional clause by the employer. Per Rubric Section 3.5 & Section 5 Step 4, each is included in `gold_skills` with `requirement_tier = "optional"` (`annotation_basis = "explicit"`) rather than overriding the employer's tier designation.
   - In `JD030` (`"Interviewing is a plus, not a must."`) and `JD050` (`"Nice to have: Interviewing."`), `"You will screen applicants and set up interviews."` refers to scheduling logistics rather than conducting interviews (Rubric Section 3.6 Rule 2), so `Interviewing` retains its explicit `optional` tier.

---

## 4. Quality Control & Validation Results

Executed `python src/validate_annotations.py` (strictly read-only, model-blind):

- **50 unique JDs (`JD001`–`JD050`) present:** Passed
- **100% canonical membership in `data/skill-list.csv`:** Passed (`228 / 228` annotations)
- **Non-empty, verbatim substring `evidence_span` traceability:** Passed (`228 / 228` spans verified against JD text, plus exact skill-name presence verified on all `227` `explicit` spans)
- **Valid `requirement_tier` (`required` | `optional`) and `annotation_basis` (`explicit` | `functional_entailment`):** Passed
- **Zero duplicate canonical skills per JD:** Passed
- **Exact agreement between `gold_skills`, `skill_annotations`, and `data/gold-standard-annotations.csv`:** Passed
- **Original source CSV SHA-256 hashes unchanged:** Passed
