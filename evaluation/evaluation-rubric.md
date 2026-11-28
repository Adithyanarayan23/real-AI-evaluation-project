# SkillLens — Phase 3: Ground-Truth & Model Evaluation Rubric

> **Phase Status:** Phase 3 (Evaluation Rubric Locked). Informed by the Phase 2 read-only dataset audit ([`analysis/dataset-audit.md`](../analysis/dataset-audit.md)), this document establishes all annotation, normalization, edge-case, and metric rules **before** any manual ground-truth labeling or performance calculation takes place.

---

## 1. Purpose & Guiding Principles

SkillLens evaluates an AI skill-tagging model used by a student job-matching platform across **50 job descriptions** (`data/job-descriptions-tagged.csv`) against an **approved taxonomy of 54 canonical skills** (`data/skill-list.csv`).

To prevent hindsight bias—where an annotator unconsciously agrees with plausible-looking AI predictions—this rubric enforces three core principles:

1. **Model-Blind Ground Truth:** Gold-standard skill sets are derived exclusively from the job description's role title, responsibilities, and stated qualifications alongside `data/skill-list.csv`, with `model_tags` masked during initial annotation.
2. **Closed-World Taxonomy:** Every gold-standard label must be an exact canonical entry from `data/skill-list.csv`.
3. **Separation of Vocabulary Formatting from Content Extraction:** Genuine 1:1 synonyms/spellings (locked upfront in [`normalization-map.json`](./normalization-map.json)) are normalized deterministically so true synonym variants are not misclassified as content hallucinations, while strict raw-string conformance is also tracked to measure production vocabulary drift.

---

## 2. Taxonomy Constraint (Closed-Vocabulary Rule)

Let $\mathcal{S}$ denote the set of **54 canonical skill names** in `data/skill-list.csv`.

1. **Strict Membership for Gold Labels:** For every job description $i \in \{1, \dots, 50\}$, the ground-truth skill set $G_i$ must satisfy $G_i \subseteq \mathcal{S}$. No free-text skills, soft skills, or invented variants may be added to $G_i$.
2. **Legitimate Out-of-Taxonomy Skills in JD Text:** If a job description states a genuine requirement or expectation that has **no** valid counterpart in $\mathcal{S}$ (for example, team interpersonal communication in `"Good communication matters in this team."`):
   - Record it optionally in a non-scored `out_of_taxonomy_observations` note column during annotation for qualitative completeness.
   - **Never** add it to $G_i$.
   - **Never** penalize the model with a False Negative for failing to emit a skill that $\mathcal{S}$ does not allow.
3. **Out-of-Taxonomy Model Predictions:** Conversely, because the model is expected to tag jobs using the platform's allowed skill vocabulary $\mathcal{S}$, any predicted tag in `model_tags` that does **not** belong to $\mathcal{S}$ (even after applying the locked synonym map in Section 3.4) cannot match any element of $G_i$ and is scored as a **False Positive (FP)**.

---

## 3. Ground-Truth & Prediction Evaluation Rules

### 3.1 Correct Tags — True Positives (TP)

A model-predicted tag $t$ on job description $i$ counts as a **True Positive (TP)** if and only if **all three** conditions hold:

1. **Valid Taxonomy Mapping:** Either $t \in \mathcal{S}$ directly as an exact canonical string, or $t$ maps deterministically to a canonical skill $s \in \mathcal{S}$ via the locked normalization policy in Section 3.4.
2. **Textual Grounding in the JD (`s ∈ G_i`):** The canonical skill $s$ is established in the ground-truth set $G_i$ by at least one of the following forms of evidence in that specific job description:
   - **Explicit Required / Daily Qualification:** Explicitly named in the JD's requirement or daily-tool clauses (`"Required: ..."`, `"We need someone who knows ..."`, `"You must be comfortable with ..."`, or `"You will use ... every day."`).
   - **Explicit Preferred / Bonus Qualification:** Explicitly named by the employer as a desired optional/preferred skill for the role (`"Bonus if you have used ..."`, `"Nice to have: ..."`, or `"... is a plus, not a must."`; see Section 3.5 for full rationale).
   - **Direct Functional Entailment from Role Responsibilities:** Directly and necessarily required to perform the stated core duty of the role, such that the task cannot be carried out without that exact taxonomy skill (e.g., a `Content Writer Intern` whose stated responsibility is `"You will write guides and product pages"` directly entails `Content Writing`, even if the qualifications sentence only lists `WordPress, Copy Editing and SEO` as in `JD024`).
3. **Set Uniqueness (No Double Counting):** Evaluation operates on sets per JD. If normalization ever maps two predicted strings on the same JD to the same canonical skill $s$, $s$ is counted at most once as a TP.

---

### 3.2 Incorrect Tags — False Positives (FP)

After deterministic normalization (Section 3.4) and per-JD set deduplication, a predicted tag $p \in \hat{Y}_i$ counts as a **False Positive (FP)** whenever $p \notin G_i$. Specifically, a prediction is incorrect under any of the following five conditions:

1. **Unsupported In-Taxonomy Skill / Company-Context Leakage:** The tag is a valid skill in $\mathcal{S}$, but nothing in the role's responsibilities or qualifications supports it. In particular, skills inferred solely from the employer's name or industry sector—such as predicting `Machine Learning` because the company is `Nimbus AI Labs`, `Kubernetes` because the company is `Lumen Cloud Systems`, `Blockchain` because the company is `Kosha Fintech`, or `SAP` because the company is `Orbit Logistics`—are **False Positives**.
2. **Out-of-Taxonomy Soft Skills & Competencies:** Generic interpersonal or workplace traits not present in `data/skill-list.csv` (such as `Leadership`, `Teamwork`, `Problem Solving`, `Communication`, and `Time Management`). Even when a JD contains generic team prose (`"Good communication matters in this team."`), `Communication` is outside $\mathcal{S}$ and therefore invalid as a platform skill tag.
3. **Overly Broad or Truncated Non-Equivalent Strings:** Predicted terms that drop essential qualifiers and become broader than any canonical taxonomy entry—specifically bare `API` (broader than `REST APIs`) and bare `Social Media` (broader than `Social Media Marketing`).
4. **Speculative / Ungrounded Inference:** Inferring a specific tool, language, or sub-skill from a broad task description when multiple alternatives exist (for example, predicting `Tableau` merely from `"build weekly reports"`, or predicting `REST APIs` merely from `"build and test the APIs"` when `REST APIs` is not specified).
5. **Taxonomy Neighbor Confusion:** Predicting a distinct sibling skill from $\mathcal{S}$ instead of the one actually supported by the text (e.g., predicting `Copywriting` when the JD specifies `Copy Editing`, or `Research` when the JD specifies `User Research`).

> **Fairness Safeguard:** A prediction is **never** penalized as a False Positive merely for using a legitimate, unambiguous synonym, initialism, or spelling variant documented in [`normalization-map.json`](./normalization-map.json) (e.g., `Financial Modeling` for `Financial Modelling`, or `Excel` for `Microsoft Excel`), provided that canonical skill belongs to $G_i$.

---

### 3.3 Missed Skills — False Negatives (FN)

A canonical skill $s \in G_i$ counts as a **False Negative (FN)** on job description $i$ if and only if $s \notin \hat{Y}_i^{\text{norm}}$ (i.e., neither $s$ nor any approved alias of $s$ in Section 3.4 was predicted by the model for $\text{JD}_i$).

To keep error reporting accurate, we distinguish three cases:

| Case | Example | Counted as FN in Primary Evaluation? | How Recorded |
| :--- | :--- | :--- | :--- |
| **Genuinely Missed Skill** | JD states `"You will use React, TypeScript, CSS and JavaScript every day"` (`JD002`), and `model_tags` omits `React` and `HTML` (`Nice to have: HTML`). | **Yes (FN)** | True extraction omission (`s ∈ G_i`, `s ∉ Ŷ_i^norm`). |
| **Present via Approved Alias / Spelling** | JD requires `Financial Modelling` (`JD007`) and `model_tags` predicts `Financial Modeling`, or JD requires `Microsoft Excel` (`JD020`) and `model_tags` predicts `Excel`. | **No (Counted as TP in Primary Normalized View)** | Credited via `normalization-map.json`; flagged separately under *Strict Raw-String Conformance* to quantify vocabulary drift. |
| **Unused Taxonomy Skill** | `AWS`, `C++`, `Java`, `Jira`, `Looker`, or `R` is neither required by $\text{JD}_i$ nor predicted by the model. | **No (True Negative)** | Neither in $G_i$ nor in $\hat{Y}_i^{\text{norm}}$; no penalty. |

---

### 3.4 Synonyms and Normalization Policy

#### Preprocessing Rules
Before set comparison in the **Primary Evaluation View**, every predicted tag string undergoes deterministic normalization:
1. Trim leading/trailing whitespace and collapse repeated internal spaces.
2. Match case-insensitively to the exact canonical casing in `data/skill-list.csv` if all characters match up to case.
3. Apply the locked 6-entry equivalence lookup in [`evaluation/normalization-map.json`](./normalization-map.json).
4. Deduplicate the resulting tags per JD into a set $\hat{Y}_i^{\text{norm}}$.

#### Approved 1:1 Canonical Alias Mapping (Locked)

Only expressions that **unambiguously denote the exact same skill or technology** in `data/skill-list.csv` are merged:

| Predicted Surface Form | Canonical Skill in `skill-list.csv` | Justification |
| :--- | :--- | :--- |
| `Excel` | `Microsoft Excel` | Standard vendor-prefix omission for the exact same spreadsheet tool. |
| `Financial Modeling` | `Financial Modelling` | US single-`l` vs. UK/Commonwealth double-`l` spelling of the identical finance skill. |
| `JS` | `JavaScript` | Universal two-letter initialism for the `JavaScript` language. |
| `ML` | `Machine Learning` | Universal two-letter initialism for `Machine Learning`. |
| `Node` | `Node.js` | Standard developer shorthand omitting the `.js` suffix of the `Node.js` runtime. |
| `Postgres` | `PostgreSQL` | Official/historical community alias for the `PostgreSQL` database. |

#### Deliberate Non-Merges (Expressions Kept Distinct)

Similar-looking strings are **not** merged when doing so would blur granularity or conflate distinct skills:

- **`API` $\not\rightarrow$ `REST APIs`:** "API" is an umbrella term covering GraphQL, gRPC, SOAP, WebSockets, and SDKs; `skill-list.csv` specifically targets `REST APIs`.
- **`Social Media` $\not\rightarrow$ `Social Media Marketing`:** Drops the marketing competency qualifier (just as bare `"Email"` is not equivalent to `"Email Marketing"`).
- **`Communication` $\not\rightarrow$ `Written English`:** Generic team communication encompasses verbal/interpersonal collaboration and is much broader than `Written English`.
- **Distinct Canonical Neighbors Inside `skill-list.csv`:**
  - `Research` $\neq$ `User Research`
  - `Content Writing` $\neq$ `Copywriting` $\neq$ `Copy Editing`
  - `Email Marketing` $\neq$ `Social Media Marketing`
  - `Java` $\neq$ `JavaScript` $\neq$ `TypeScript`

*(Note: Alongside Primary Normalized Metrics, Phase 5 scoring scripts will also output a supplementary **Strict Exact-String View**—with alias mapping disabled—so we can report the exact F1 impact of unnormalized model outputs on downstream string-based matching.)*

---

### 3.5 Policy on Required vs. Preferred / Nice-to-Have / Optional Skills

#### Empirical Context from Phase 2 Audit
Every one of the 50 job descriptions in `data/job-descriptions-tagged.csv` contains:
- A **primary requirement clause** (`"You will use ... every day."` [19], `"We need someone who knows ..."` [14], `"Required: ..."` [10], or `"You must be comfortable with ..."` [7]), **and**
- One **explicitly optional/preferred skill clause** (`"Bonus if you have used ..."` [20], `"Nice to have: ..."` [15], or `"... is a plus, not a must."` [15]).

#### Explicit Policy Decision
**Both `required` skills and explicitly stated `optional` (`Bonus` / `Nice to have` / `is a plus, not a must`) skills are INCLUDED in the Primary Ground-Truth Skill Set $G_i = G_i^{\text{req}} \cup G_i^{\text{opt}}$.**

During manual annotation, every gold skill in $G_i$ is tagged with its `requirement_tier` (`required` vs. `optional`) so nothing is conflated in the underlying data.

#### Rationale
1. **Alignment with Student Job-Matching Purpose:** In a skill-based student matching platform, employer-stated bonus/preferred skills (e.g., `SEO` on a Content Writer role, `Python` on a Data Analyst role, or `Zendesk` on a Customer Support role) are genuine, role-relevant matching signals. Surfacing opportunities to students who possess desired bonus skills improves match relevance, whereas hiding those tags suppresses legitimate matches.
2. **Internship Framing of Core Domain Skills:** In several internship JDs in this corpus, prior experience in a foundational domain skill is phrased gently for entry-level applicants as `"Nice to have"` or `"Bonus"`—for example, `JD029` (`Customer Support Intern`: `"Nice to have: Customer Support"`), `JD038` (`Machine Learning Intern`: `"Bonus if you have used Machine Learning"`), and `JD047` (`Finance Intern`: `"Nice to have: Accounting"`). Excluding optional clauses from $G_i$ would absurdly classify `Machine Learning` on a Machine Learning internship or `Accounting` on a Finance internship as a "False Positive" if predicted!
3. **Fixed, Objective Metric Denominators:** Treating optional skills as a conditional "don't-care" bucket (counting them as TP when predicted, but ignoring them when omitted) would cause the effective ground-truth denominator to shift depending on model behavior. Including $G_i^{\text{req}} \cup G_i^{\text{opt}}$ locks $|G_i|$ deterministically for every JD independently of `model_tags`.
4. **Preserving Priority Visibility via Stratified Recall:** Because missing a mandatory daily tool is higher-severity than missing a bonus skill, recording `requirement_tier` allows Phase 5 to report **Required-Skill Recall ($R_{\text{req}}$)** alongside **Optional-Skill Recall ($R_{\text{opt}}$)** and a supplementary `required-only` sensitivity table without altering the primary metric definition.

---

### 3.6 Handling Ambiguous Cases & Resolution Procedure

| Ambiguity Type | Concrete Pattern in Corpus | Rubric Rule |
| :--- | :--- | :--- |
| **1. Broad Task Phrases** | `"You will build and test the APIs behind the app"` (`JD013`), `"build weekly reports"`, `"build screens for the customer app"`, `"run campaigns on two channels"`. | **Exclude specific tools/sub-types unless stated.** Generic `"APIs"` does **not** establish `REST APIs`; `"weekly reports"` does **not** establish `Tableau` or `Power BI`; `"campaigns on two channels"` does **not** establish which channels. |
| **2. Indirectly Implied Skills** | Role title + core task sentence vs. explicit skill list (e.g., `JD024` `Content Writer Intern`: `"You will write guides and product pages"` vs. `JD030` `HR Intern`: `"screen applicants and set up interviews"`). | Apply the **Strict Entailment Test**: include an un-listed taxonomy skill *only* if performing the stated duty literally *is* that canonical skill (`write guides and product pages` $\Rightarrow$ `Content Writing`). Do **not** infer `Interviewing` (conducting interviews) merely from `"set up interviews"` (scheduling logistics). |
| **3. Generic Boilerplate** | `"Good communication matters in this team."` (present verbatim in all 50/50 JDs) and `"Stipend: Rs X,000 a month."` | **Exclude completely.** Boilerplate team-culture text never maps to `Written English` (which requires explicit mention) and never justifies soft-skill tags. |
| **4. Company Name / Industry Context** | Employer names such as `Nimbus AI Labs`, `Lumen Cloud Systems`, `Kosha Fintech`, `Orbit Logistics`, `Saffron Foods`, `Pebble Health`. | **Exclude completely.** Company names describe the employer's business domain, not the intern's required skill set (e.g., an HR Intern at `Kosha Fintech` does not use `Blockchain`). |
| **5. Unrelated / Incidental Context** | Domain nouns describing business objects rather than candidate skills (e.g., `"orders and returns"`, `"rank products"`, `"close the books"` when not naming a tool). | **Exclude** unless the phrase directly names or strictly entails a canonical skill in `data/skill-list.csv`. |
| **6. Negated vs. Hedged Statements** | True negation/exclusion (`"No prior X needed"`, `"We do not use X"`) vs. hedged optionality (`"X is a plus, not a must"` in 15 JDs). | **True negation/exclusion $\rightarrow$ Exclude.** **Hedged optionality (`"X is a plus, not a must"`) $\rightarrow$ Include with `requirement_tier = optional`**, because `"not a must"` only negates *mandatory* status while `"is a plus"` explicitly affirms *desired* skill relevance. |
| **7. Coordinated Multi-Skill Phrases** | `"We need someone who knows Python, Statistics and Microsoft Excel"` or role header `"UI/UX Design Intern"`. | **Decompose into atomic canonical skills** in `data/skill-list.csv`. Each supported canonical skill counts independently; composite role titles like `"UI/UX Design Intern"` do not invent a `"UI/UX"` tag outside $\mathcal{S}$ nor auto-imply all five UX skills (`Figma`, `Wireframing`, `Prototyping`, `User Research`, `Design Systems`) beyond those supported in the JD body. |

#### Deterministic 5-Step Resolution Procedure for Borderline Cases
Whenever an annotator encounters a borderline skill candidate $s$ on $\text{JD}_i$:
1. **Taxonomy Gate:** Is $s$ an exact entry in `data/skill-list.csv` (or mapped 1:1 via `normalization-map.json`)? If **no** $\rightarrow$ exclude from $G_i$ (record in `out_of_taxonomy_observations` only if genuinely required by JD prose).
2. **Source Gate:** Does the evidence come solely from `company` name or the shared `"Good communication matters in this team."` boilerplate? If **yes** $\rightarrow$ exclude.
3. **Negation Check:** Does the text state that $s$ is *not* used or *not* relevant (as opposed to `"is a plus, not a must"`)? If **yes** $\rightarrow$ exclude.
4. **Explicit vs. Entailment Check:** Is $s$ explicitly named as a required/daily or optional/bonus skill?
   - If **explicitly required/daily** $\rightarrow$ include with `tier = required`.
   - If **explicitly optional/bonus/nice-to-have/plus** $\rightarrow$ include with `tier = optional`.
   - If **not explicitly named**, ask: *Can the stated core task sentence be performed at all without skill $s$, or could another tool/method satisfy it?* Only if $s$ is strictly unavoidable (`write guides and product pages` $\Rightarrow$ `Content Writing`) $\rightarrow$ include with `tier = required` and log rationale in `notes`; otherwise $\rightarrow$ exclude.
5. **Audit Trail:** Record the verbatim evidence substring from `description` justifying $s$. Any borderline decision must include a one-sentence explanation in `notes`.

---

## 4. Evaluation Metrics Specification

*(Note: Metric formulas are defined here to lock the experimental protocol; no scores are computed in Phase 3.)*

For each job description $i \in \{1, \dots, N\}$ ($N = 50$), let:
- $G_i \subseteq \mathcal{S}$ be the human-verified ground-truth set of canonical skills.
- $\hat{Y}_i$ be the deduplicated set of normalized model-predicted tags ($\hat{Y}_i^{\text{norm}}$ in the Primary View; raw $\hat{Y}_i^{\text{raw}}$ in the Supplementary Strict View).

### 4.1 Per-JD Confusion Counts

$$TP_i = |\hat{Y}_i \cap G_i|, \qquad FP_i = |\hat{Y}_i \setminus G_i|, \qquad FN_i = |G_i \setminus \hat{Y}_i|$$

### 4.2 Precision, Recall, and F1 Definitions

$$\text{Precision} = \frac{TP}{TP + FP}, \qquad \text{Recall} = \frac{TP}{TP + FN}, \qquad \text{F1} = \frac{2 \times \text{Precision} \times \text{Recall}}{\text{Precision} + \text{Recall}}$$

### 4.3 Zero-Denominator Edge-Case Rules

To guarantee well-defined deterministic arithmetic across all aggregations (per-JD, per-skill, and corpus-level):

1. **Zero Predicted Tags ($TP + FP = 0$, i.e., $|\hat{Y}| = 0$):**
   - If $|G| = 0$ as well (both empty): $\text{Precision} = 1.0$, $\text{Recall} = 1.0$, $\text{F1} = 1.0$.
   - If $|G| > 0$ (model predicted nothing despite valid skills existing): $\text{Precision} = 0.0$, $\text{Recall} = 0.0$, $\text{F1} = 0.0$.
2. **Zero Ground-Truth Skills ($TP + FN = 0$, i.e., $|G| = 0$):**
   - If $|\hat{Y}| > 0$ (model predicted tags when none belong): $\text{Precision} = 0.0$, $\text{Recall} = 0.0$, $\text{F1} = 0.0$.
   - For per-skill breakdowns on the 6–9 taxonomy skills with zero ground-truth support across all 50 JDs ($|G^{(s)}| = 0$): report raw $FP^{(s)}$ counts separately and exclude zero-support skills from Macro-Skill Recall averages (while flagging any skill with $FP^{(s)} > 0$, such as `SAP`, `Kubernetes`, or `Blockchain`).
3. **Zero Sum of Precision and Recall ($\text{Precision} + \text{Recall} = 0$, i.e., $TP = 0$):**
   - $\text{F1} = 0.0$.

### 4.4 Aggregation Hierarchy Across the 50 Job Descriptions

1. **Primary Headline Metric — Corpus Micro-Averaged Precision, Recall, and F1:**
   Sums confusion counts across all 50 job descriptions before dividing:
   $$TP_{\text{micro}} = \sum_{i=1}^{50} TP_i, \qquad FP_{\text{micro}} = \sum_{i=1}^{50} FP_i, \qquad FN_{\text{micro}} = \sum_{i=1}^{50} FN_i$$
   $$\text{Precision}_{\text{micro}} = \frac{TP_{\text{micro}}}{TP_{\text{micro}} + FP_{\text{micro}}}, \quad \text{Recall}_{\text{micro}} = \frac{TP_{\text{micro}}}{TP_{\text{micro}} + FN_{\text{micro}}}, \quad \text{F1}_{\text{micro}} = \frac{2 \, \text{Precision}_{\text{micro}} \, \text{Recall}_{\text{micro}}}{\text{Precision}_{\text{micro}} + \text{Recall}_{\text{micro}}}$$
   *Why Micro-Averaging is Primary:* Every individual skill-tag decision directly affects student-opportunity matching links, and JD tag counts vary from 1 to 7 tags. Micro-averaging weights every tag instance equally without allowing 1-tag JDs (such as `JD010`) to carry the same weight as 6–7 tag JDs.
2. **Supplementary Job-Level View — Per-JD & Macro-Averaged Metrics Across 50 JDs:**
   Computes $\text{Precision}_i, \text{Recall}_i, \text{F1}_i$ for each JD $i$ and averages equally across the 50 postings ($\text{Macro-P}_{\text{JD}} = \frac{1}{50}\sum_{i=1}^{50}\text{Precision}_i$, etc.), paired with **Exact-Set Match Rate** ($\frac{1}{50}\sum_{i=1}^{50} \mathbb{I}[\hat{Y}_i = G_i]$) to show how consistently whole job postings are tagged without error.
3. **Supplementary Diagnostic Views (Phase 5):**
   - **Required-Tier Recall vs. Optional-Tier Recall:** Separate recall on mandatory skills ($G_i^{\text{req}}$) vs. bonus/preferred skills ($G_i^{\text{opt}}$), plus a secondary `required-only` metric sensitivity check.
   - **Normalized (Primary) vs. Strict Exact-String Conformance:** Quantifies how much error stems from pure naming/spelling drift (`Excel`, `Financial Modeling`, `Node`, `JS`, `ML`, `Postgres`) versus substantive false positives and false negatives.

---

## 5. Manual Ground-Truth Annotation Workflow (Designed for Phase 4)

To ensure all 50 job descriptions are labeled consistently, auditable by a second reviewer, and uncontaminated by `model_tags`, Phase 4 will follow this five-step manual workflow:

### Step 1 — Generate a Model-Blind Annotation Worksheet
Extract `jd_id`, `title`, `company`, and `description` from `data/job-descriptions-tagged.csv` **without `model_tags`** when reviewing each JD. Keep `data/skill-list.csv` open alongside the rubric as the sole allowed label menu.

### Step 2 — Clause-by-Clause Evidence Reading
For each JD (`JD001` through `JD050`):
1. Read `title` and the responsibility sentence in `description`; check whether any skill in `data/skill-list.csv` is strictly entailed by the duty itself (Section 3.6, Rule 2).
2. Read the primary requirement sentence (`Required:`, `We need someone who knows`, `You must be comfortable with`, `You will use ... every day`) and map every explicitly listed skill to `data/skill-list.csv` with `requirement_tier = required`.
3. Read the optional/preferred sentence (`Bonus if you have used`, `Nice to have:`, `is a plus, not a must`) and map the stated skill to `data/skill-list.csv` with `requirement_tier = optional`.
4. Ignore `company` name domain words and ignore the `"Good communication matters in this team."` boilerplate sentence.

### Step 3 — Record Structured Ground-Truth Rows With Verbatim Evidence
Store annotations in `evaluation/ground-truth-labels.csv` (one row per `(jd_id, gold_skill)` pair, or structured per-JD table with per-skill evidence) capturing:
- `jd_id`: Job identifier (`JD001`–`JD050`).
- `canonical_skill`: Exact string from `data/skill-list.csv`.
- `requirement_tier`: `required` or `optional`.
- `evidence_type`: `explicit_required`, `explicit_optional`, or `implied_responsibility`.
- `evidence_span`: Exact verbatim substring from `description` (and `title` if entailed) supporting the label.
- `notes`: Required whenever `evidence_type == implied_responsibility` or a borderline/ambiguous phrase was adjudicated; optional `out_of_taxonomy` notes stored separately if applicable.

### Step 4 — Automated Schema & Taxonomy Validation (`src/validate_labels.py`)
Before looking at `model_tags` or running any metrics, run a validation check confirming:
- All 50 `jd_id`s (`JD001`–`JD050`) are annotated.
- Every `canonical_skill` is a 100% exact string match to `data/skill-list.csv`.
- Zero duplicate `(jd_id, canonical_skill)` pairs exist (if a skill is both implied by the duty and explicitly listed, record the explicit clause once; if listed as optional despite matching the internship domain—such as `JD029`, `JD038`, `JD047`—record the explicit JD clause and note the nuance consistently).
- Every `evidence_span` is a non-empty verbatim substring of that JD's `description` / `title`.

### Step 5 — Consistency Cross-Check Across Role Tracks
Group the 50 blind annotations by the 10 internship `title` tracks (5 JDs per track) and verify that identical responsibility sentences and phrasing templates received identical inclusion/exclusion decisions across the entire corpus before locking `evaluation/ground-truth-labels.csv`.
