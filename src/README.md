# Evaluation & Audit Source Code (`src/`)

## Purpose

This directory contains **reusable, deterministic Python scripts** that power every quantitative step of SkillLens — starting with the non-destructive Phase 1 dataset audit and extending in later phases to ground-truth validation, metric computation, and error-breakdown generation.

Centralizing executable logic in `src/` ensures that every number cited in `docs/` and `results/` can be regenerated from scratch with a single command.

> **Current Status — Phase 5 Complete:** [`audit_datasets.py`](./audit_datasets.py) (Phase 2), [`validate_annotations.py`](./validate_annotations.py) (Phase 4), and [`evaluate_model.py`](./evaluate_model.py) (Phase 5) are implemented and verified.

---

## Implemented Scripts & Responsibilities

Scripts follow clear single-responsibility boundaries and read-only access to `data/` and `evaluation/`:

- **`integrity.py` *(Shared Helper)***
  - Provides `sha256_normalized(path)`, `EXPECTED_SOURCE_SHA256`, `update_output_manifest()`, and `verify_outputs_against_manifest()` so locked input hashes stay fixed while generated output digests are tracked in `results/manifest.json`.
- **`reports.py` *(Markdown Report Builders)***
  - Houses `render_error_sections()`, `build_error_analysis_markdown()`, `build_evaluation_report_markdown()`, and `render_comparison_report()` so Markdown formatting is separated cleanly from metric computation in `evaluate_model.py` and `run_candidate_experiment.py`.
- **`templates/` *(Report Markdown Templates)***
  - `string.Template` Markdown files (`dataset_audit.md.tpl`, `error_analysis_section.md.tpl`, `error_analysis.md.tpl`, `evaluation_report.md.tpl`, `comparison_report.md.tpl`) populated dynamically from computed statistics without hard-coded report numbers.
- **`audit_datasets.py` *(Phase 2 — Implemented)***
  - Organized into six self-documented sections: (1) Dataset Loading, (2) Data Quality Analysis, (3) Model Tag Analysis, (4) Vocabulary Comparison, (5) File Integrity, and (6) Report Generation.
  - Performs a strictly read-only inspection of `data/job-descriptions-tagged.csv` and `data/skill-list.csv`, verifying line-ending-normalized SHA-256 hashes before and after execution and refusing to overwrite outputs if integrity fails.
  - Run from the repository root via `python -m src.audit_datasets` (or `python -m src.audit_datasets --no-json`) to deterministically generate `docs/dataset-audit.md` and `results/audit_summary.json`.
- **`validate_annotations.py` *(Phase 4 — Implemented)***
  - Read-only, model-blind validator checking `data/gold-standard-annotations.json` and `data/gold-standard-annotations.csv` against `data/job-descriptions-tagged.csv` (`jd_id`, `title`, `description`) and `data/skill-list.csv`.
  - Run from the repository root via `python -m src.validate_annotations`. Verifies 50 unique JDs (`JD001`–`JD050`), canonical taxonomy membership, non-empty verbatim `evidence_span` traceability, valid `requirement_tier` and `annotation_basis` values, per-JD uniqueness, JSON/CSV agreement, and unchanged line-ending-normalized source SHA-256 digests without silently modifying annotations.
- **`evaluate_model.py` *(Phase 5 — Implemented)***
  - Organized into self-documented sections: (1) Input Integrity & Data Loading, (2) Tag Normalization & Set Preparation, (3) Metric Calculation (Primary & Supplemental), (4) Error Pattern Classification & Quantification, (5) CSV/JSON Artifact Export (delegating Markdown report rendering to `src/reports.py`), and (6) Additive Diagnostic Views.
  - Compares `model_tags` against `data/gold-standard-annotations.json` under `evaluation/evaluation-rubric.md` and `evaluation/normalization-map.json`, verifying line-ending-normalized upstream SHA-256 hashes before and after execution.
  - Run via `python -m src.evaluate_model` from the repository root to deterministically generate `results/metrics.json`, `results/per_jd_metrics.csv`, `results/labels.csv`, `results/error_examples.csv`, `results/error_analysis.md`, `results/required_only_metrics.json`, `results/leakage_check.csv`, and `docs/evaluation-report.md`.
- **`make_rater_sheet.py` & `agreement.py` *(Second-Rater Agreement)***
  - `python -m src.make_rater_sheet` samples 10 JDs (fixed seed) into `results/rater2-blank.csv` with empty `required_skills` and `optional_skills` columns; `python -m src.agreement` scores a human-filled `results/rater2.csv` against gold (per-JD exact match, item agreement %, and presence/absence Cohen's `κ` over 54 skills × rated JDs) into `results/agreement_metrics.json`.
- **Candidate Scripts (`experiments/phase6_candidate/`)**
  - Run from the repository root via `python -m experiments.phase6_candidate.run_candidate_experiment`, `python -m experiments.phase6_candidate.test_extractor`, and `python -m experiments.phase6_candidate.run_heldout`.

---

## Implementation & Reproducibility Conventions

1. **Minimal Dependencies:** Prefer Python 3.10+ standard library modules (`csv`, `json`, `pathlib`, `collections`, `hashlib`, `argparse`, `statistics`) so any reviewer can run the pipeline without fragile environment setup.
2. **Repository-Root Relative Paths:** Scripts resolve paths relative to the repository root (via `pathlib.Path(__file__).resolve().parent.parent`) rather than relying on hardcoded absolute paths.
3. **Read-Only Access to `data/`:** Scripts must never open files inside `data/` with write or append modes.
4. **Deterministic Ordering:** Always sort sets, keys, and output rows deterministically before writing CSV/JSON artifacts so re-running scripts produces byte-identical diffs in version control.
5. **Explicit Missing-Data Handling:** If `data/job-descriptions-tagged.csv` or `data/skill-list.csv` is absent, scripts must exit cleanly with an informative message stating which file is missing in `data/`.
