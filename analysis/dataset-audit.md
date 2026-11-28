# SkillLens — Phase 2: Read-Only Dataset Audit Report

> **Scope Notice:** Generated deterministically by [`src/audit_datasets.py`](../src/audit_datasets.py). All findings are descriptive, read-only observations. No source files were modified, no ground-truth labels were assigned, and no model tags were judged correct or incorrect.

## 1. File Integrity & Dataset Structure
| File | Path | Rows | Columns | Encoding | Hash Basis | Normalized Size (Bytes) | SHA-256 (LF-Normalized) |
| :--- | :--- | ---: | ---: | :--- | :--- | ---: | :--- |
| `job-descriptions-tagged.csv` | `data/job-descriptions-tagged.csv` | 50 | 5 | ASCII (valid UTF-8, no BOM) | `LF-normalized (\r\n -> \n)` | 18,728 | `9ca7b9560cd12d372a61197807cf2f553dfdd10b691a426bc9429dea6c9e4753` |
| `skill-list.csv` | `data/skill-list.csv` | 54 | 1 | ASCII (valid UTF-8, no BOM) | `LF-normalized (\r\n -> \n)` | 542 | `e4d7c48930ca2c361ebf7adf0220b16f50dcf2d41914ac56eda18e7c578c0767` |

**`data/job-descriptions-tagged.csv` columns**
- `jd_id`: string (structured ID, `JD###`)
- `title`: string (categorical text)
- `company`: string (categorical text)
- `description`: string (free-text paragraph)
- `model_tags`: string (semicolon-delimited tag list, `; `)

**`data/skill-list.csv` columns**
- `skill`: string (canonical skill name)

## 2. Job Description Dataset Quality (`job-descriptions-tagged.csv`)
- **Total job descriptions:** `50` (`JD001 to JD050`)
- **Uniqueness & duplicates:** `50` unique `jd_id`s (`0` duplicate IDs, `0` duplicate rows, `0` duplicate descriptions)
- **Missing or blank values per column:** `jd_id`=0, `title`=0, `company`=0, `description`=0, `model_tags`=0
- **Malformed or unusually short descriptions:** `0`
- **Description length:** `253–316` chars (mean `284.96`); `40–52` words (mean `48.02`)
- **Role & company coverage:** `10` internship titles (5 JDs each) across `10` companies (2–9 JDs each)
- **Recurring prose clauses across all 50 JDs:**
  - Primary skill clauses (50/50 JDs): `"You will use"` (19), `"We need someone who knows"` (14), `"Required:"` (10), `"You must be comfortable with"` (7)
  - Optional/bonus skill clauses (50/50 JDs): `"Bonus if you have used"` (20), `"Nice to have:"` (15), `"is a plus, not a must."` (15)
  - Shared sentence `"Good communication matters in this team."` in `50/50` JDs

## 3. Model Tag Analysis (`model_tags`)
- **Delimiter consistency:** `True` (strictly `; `-separated; `0` delimiter issues; `0` within-JD duplicate tags)
- **Tag totals:** `200` total predicted tag instances across `61` unique tag strings
- **Predicted tags per JD:** min `1` (JD010), max `7` (JD011), mean `4.00`, median `4.0`
- **Distribution (`tag_count: jd_count`):** `1` tags=1 JDs, `2` tags=5 JDs, `3` tags=14 JDs, `4` tags=12 JDs, `5` tags=10 JDs, `6` tags=7 JDs, `7` tags=1 JDs
- **Formatting checks:** `0` extra-space tags, `0` lowercase-initial tags, `0` case collisions; punctuated tags: `Node.js`

### Tag Frequencies (All 61 Unique Predicted Strings)
| Count | Unique Strings | Predicted Tags |
| ---: | ---: | :--- |
| 10 | 1 | `Python` |
| 8 | 1 | `Microsoft Excel` |
| 7 | 1 | `Leadership` |
| 6 | 3 | `Git`, `SQL`, `Statistics` |
| 5 | 5 | `Email Marketing`, `Excel`, `PyTorch`, `Recruiting`, `SEO` |
| 4 | 13 | `Accounting`, `Customer Support`, `Data Cleaning`, `Financial Modeling`, `Google Analytics`, `Machine Learning`, `Node`, `Pandas`, `Research`, `SAP`, `Tally`, `Wireframing`, `Written English` |
| 3 | 18 | `Blockchain`, `CSS`, `Canva`, `Content Writing`, `Copywriting`, `Design Systems`, `Figma`, `HR Operations`, `Interviewing`, `JavaScript`, `Kubernetes`, `Problem Solving`, `React`, `Teamwork`, `TypeScript`, `User Research`, `WordPress`, `Zendesk` |
| 2 | 7 | `Communication`, `Docker`, `GST`, `PostgreSQL`, `Prototyping`, `Social Media Marketing`, `Tableau` |
| 1 | 12 | `API`, `Copy Editing`, `Financial Modelling`, `HTML`, `JS`, `ML`, `Node.js`, `Postgres`, `Power BI`, `REST APIs`, `Social Media`, `Time Management` |

### Competing Surface Variants Within `model_tags`
- `API` (1x) vs. `REST APIs` (1x)
- `Excel` (5x) vs. `Microsoft Excel` (8x)
- `Financial Modeling` (4x) vs. `Financial Modelling` (1x)
- `JS` (1x) vs. `JavaScript` (3x)
- `ML` (1x) vs. `Machine Learning` (4x)
- `Node` (4x) vs. `Node.js` (1x)
- `Postgres` (1x) vs. `PostgreSQL` (2x)
- `Social Media` (1x) vs. `Social Media Marketing` (2x)

## 4. Approved Skill List Audit (`skill-list.csv`)
- **Approved skill column:** `skill` | **Total skills:** `54` (`54` unique)
- **Duplicates, blanks & spacing:** `0` exact duplicates, `0` case-insensitive duplicates, `0` blanks, `0` spacing anomalies
- **Ordering & conventions:** ASCII-sorted = `True`; punctuated skills: `C++`, `Node.js`; British spelling: `Financial Modelling`; lexical neighbor pairs: `Copy Editing / Copywriting`, `Email Marketing / Social Media Marketing`, `Research / User Research`; no generic soft-skill labels (only `Written English`)
- **Approved skills never appearing verbatim in any JD description (9):** `AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`

## 5. Vocabulary Comparison (`model_tags` vs. `skill-list.csv`)
| Comparison Category | Unique Strings | Tag Instances | Share of 200 Instances |
| :--- | ---: | ---: | ---: |
| Exact taxonomy matches | 48 | 166 | 83.0% |
| Non-exact predicted strings | 13 | 34 | 17.0% |
| Approved skills never predicted | 6 | 0 | — |

### 5.1 Non-Exact Predicted Tags With Alias / Spelling Candidates (8 Strings, 18 Instances)
| Predicted Tag | Count | JDs | Candidate Approved Skill | Relationship |
| :--- | ---: | :--- | :--- | :--- |
| `API` | 1 | `JD023` | `REST APIs` | shortened form / token subset |
| `Excel` | 5 | `JD020`, `JD030`, `JD031`, `JD047`, `JD050` | `Microsoft Excel` | shortened form / token subset |
| `Financial Modeling` | 4 | `JD007`, `JD017`, `JD027`, `JD047` | `Financial Modelling` | spelling variant (US vs UK) |
| `JS` | 1 | `JD022` | `JavaScript` | acronym / initialism |
| `ML` | 1 | `JD048` | `Machine Learning` | acronym / initialism |
| `Node` | 4 | `JD003`, `JD013`, `JD023`, `JD043` | `Node.js` | shortened form / token subset |
| `Postgres` | 1 | `JD033` | `PostgreSQL` | shortened form / token subset |
| `Social Media` | 1 | `JD045` | `Social Media Marketing` | shortened form / token subset |

### 5.2 Out-of-Vocabulary Soft-Skill Tags With No Lexical Match (5 Strings, 16 Instances)
| Predicted Tag | Count | JDs | Preliminary Observation |
| :--- | ---: | :--- | :--- |
| `Communication` | 2 | `JD023`, `JD031` | Out-of-list soft skill / competency |
| `Leadership` | 7 | `JD003`, `JD011`, `JD015`, `JD025`, `JD026`, `JD030`, `JD040` | Out-of-list soft skill / competency |
| `Problem Solving` | 3 | `JD013`, `JD027`, `JD046` | Out-of-list soft skill / competency |
| `Teamwork` | 3 | `JD001`, `JD019`, `JD039` | Out-of-list soft skill / competency |
| `Time Management` | 1 | `JD008` | Out-of-list soft skill / competency |

### 5.3 Approved Skills Not Observed Among Predictions (6 Skills)
| Approved Skill | Predicted Count | Verbatim JD Mentions | Preliminary Note |
| :--- | ---: | ---: | :--- |
| `AWS` | 0 | 0 | Not an automatic false negative; requires per-JD check |
| `C++` | 0 | 0 | Not an automatic false negative; requires per-JD check |
| `Java` | 0 | 0 | Not an automatic false negative; requires per-JD check |
| `Jira` | 0 | 0 | Not an automatic false negative; requires per-JD check |
| `Looker` | 0 | 0 | Not an automatic false negative; requires per-JD check |
| `R` | 0 | 0 | Not an automatic false negative; requires per-JD check |

## 6. Limitations & Dataset Readiness Conclusion
1. **Audit Scope Limitation:** String matching measures taxonomy alignment only, not factual correctness for individual job descriptions. Non-exact matches are not automatically errors, and unpredicted skills are not automatically false negatives.
2. **Questions Deferred to Phase 3 Methodology:** Labeling guidelines must explicitly define (a) how optional/bonus skills (`Bonus`, `Nice to have`, `plus, not a must`) are treated relative to required skills, and (b) how strict exact-match scoring vs. alias-normalized scoring is reported.
3. **Readiness Conclusion:** Both `data/job-descriptions-tagged.csv` (50 valid, unique records) and `data/skill-list.csv` (54 unique canonical skills) are clean, intact, and **ready for Phase 3 (Evaluation Methodology & Ground-Truth Labeling)**.
