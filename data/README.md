# Datasets & Gold-Standard Annotations (`data/`)

## Purpose

This directory holds the **original, unmodified source datasets** (`job-descriptions-tagged.csv` and `skill-list.csv`) together with the **Phase 4 human-curated ground-truth exports** (`gold-standard-annotations.json` and `gold-standard-annotations.csv`).

> **Current Status — Phase 4 Complete:** Both original source CSVs remain byte-for-byte untouched (verified via SHA-256), and model-blind ground-truth annotations for all 50 JDs are validated via [`src/validate_annotations.py`](../src/validate_annotations.py).

---

## Directory Contents & Checksums

```text
data/
├── README.md
├── job-descriptions-tagged.csv      (18,779 bytes | Original Read-Only Source | SHA-256: 7822ec510c9fdc4435b7d29db01357386f4dfa125d86185485967b82b568867d)
├── skill-list.csv                   (597 bytes    | Original Read-Only Source | SHA-256: 9f78f1822dce52cbe2492b54c70006fad7a77334e1b074411f4e28db982fcec2)
├── gold-standard-annotations.json   (Phase 4 structured ground truth: 50 JDs with verbatim evidence, tiers, basis, and notes)
└── gold-standard-annotations.csv    (Phase 4 tabular ground-truth export for side-by-side review)
```

### 1. `job-descriptions-tagged.csv` *(Immutable Source Input)*
- **Role:** Primary evaluation corpus containing the 50 fictional job descriptions (`JD001`–`JD050`), titles, companies, descriptions, and AI-generated `model_tags`.

### 2. `skill-list.csv` *(Immutable Source Input)*
- **Role:** Controlled skill vocabulary defining all 54 allowed canonical skill names.

### 3. `gold-standard-annotations.json` *(Phase 4 Ground Truth — Canonical Rich Format)*
- **Role:** Model-blind ground-truth dataset containing one JSON record per JD (`JD001`–`JD050`) with `gold_skills`, per-skill `skill_annotations` (`canonical_skill`, `requirement_tier`, verbatim `evidence_span`, `annotation_basis`), `out_of_taxonomy_observations`, and `annotation_notes`.

### 4. `gold-standard-annotations.csv` *(Phase 4 Ground Truth — Tabular Export)*
- **Role:** Convenient 50-row CSV summary derived from `gold-standard-annotations.json` listing `; `-separated `gold_skills`, `required_skills`, `optional_skills`, `functional_entailment_skills`, `gold_skill_count`, `out_of_taxonomy_observations`, and `annotation_notes`.

---

## Data Preservation & Immutability Rules

To guarantee reproducibility and auditability across all project phases:

1. **Never modify source files in place:** Do not edit cell values, rename headers, strip whitespace, change character encodings, re-save from spreadsheet editors, or normalize tag formatting inside `data/job-descriptions-tagged.csv` or `data/skill-list.csv`.
2. **No synthetic or placeholder data:** If source files are missing, scripts and documentation must report them as absent rather than generating mock records.
3. **Preserve strict provenance:** Original inputs (`job-descriptions-tagged.csv`, `skill-list.csv`) are never edited; Phase 4 model-blind reference annotations (`gold-standard-annotations.json`, `gold-standard-annotations.csv`) are stored alongside them as versioned ground truth, while normalization rules live in `evaluation/` and script-generated metrics live in `results/` and `experiments/`.
4. **Checksum verification:** Every audit, validation, and evaluation script verifies the exact SHA-256 digests of `job-descriptions-tagged.csv` and `skill-list.csv` before and after execution.

---

## Component Workflow

1. **Phase 2 Read-Only Audit:** [`src/audit_datasets.py`](../src/audit_datasets.py) inspects `job-descriptions-tagged.csv` and `skill-list.csv` in byte-read mode and writes [`analysis/dataset-audit.md`](../analysis/dataset-audit.md) and [`results/audit_summary.json`](../results/audit_summary.json).
2. **Phase 4 Model-Blind Ground Truth:** Human-curated annotations in `gold-standard-annotations.json` and `gold-standard-annotations.csv` are verified against `job-descriptions-tagged.csv` and `skill-list.csv` via [`src/validate_annotations.py`](../src/validate_annotations.py).
3. **Phase 5 & Phase 6 Evaluation:** [`src/evaluate_model.py`](../src/evaluate_model.py) and [`experiments/phase6_candidate/run_candidate_experiment.py`](../experiments/phase6_candidate/run_candidate_experiment.py) open files in `data/` strictly in read-only mode and assert zero byte changes upon completion.
