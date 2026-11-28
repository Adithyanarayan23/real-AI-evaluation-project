# Submission Reports (`report/`)

## Purpose

This directory contains the **final, submission-ready deliverables** synthesizing Phases 1–6 of the SkillLens AI evaluation study. Every number cited in these documents traces directly to deterministic script outputs in [`results/`](../results/), [`analysis/`](../analysis/), and [`experiments/phase6_candidate/`](../experiments/phase6_candidate/).

---

## Contents

1. **[`results-overview.md`](./results-overview.md) *(Start Here — 5-Minute Reviewer Summary)***
   - One-page executive snapshot covering the problem, baseline vs. candidate metrics table, the three mechanistic error patterns, candidate architecture summary, key methodological caveats, and direct links to all artifacts.
2. **[`final-evaluation-report.md`](./final-evaluation-report.md) *(Complete Work-Sample Report)***
   - Full technical report covering Executive Summary, Dataset & Closed-World Evaluation Setup, Baseline Performance (`Micro-F1 = 0.7944` normalized; `0.7196` strict raw), 3-Pattern Error Analysis (`88` errors), Deterministic Clause-Grounded Two-Tier Candidate Implementation (`Micro-F1 = 0.9978` on dev benchmark), Limitations (non-held-out synthetic corpus, deterministic PoC vs. live LLM), and Realistic Future Work.

---

## Traceability Standard

- **Zero Unverified Claims:** All baseline statistics come from [`results/metrics.json`](../results/metrics.json) (`python src/evaluate_model.py`), all audit statistics from [`results/audit_summary.json`](../results/audit_summary.json) (`python src/audit_datasets.py`), and all candidate statistics from [`experiments/phase6_candidate/candidate_metrics.json`](../experiments/phase6_candidate/candidate_metrics.json) (`python experiments/phase6_candidate/run_candidate_experiment.py`).
