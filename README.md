# SkillLens

SkillLens evaluates how reliably an AI model tags 50 fictional job descriptions with skills from a fixed 54-skill list. It compares the tags with model-blind gold labels, counts right, wrong and missed tags, groups the errors into patterns, and tests one candidate fix (in-sample only).

**Start here:** [`SUBMISSION.pdf`](./SUBMISSION.pdf), [`results/labels.csv`](./results/labels.csv)

## Folder map
- `data/`: source CSVs, gold labels, empty held-out templates
- `evaluation/`: rubric, alias map, annotation log
- `src/`: audit, validation, evaluation, rater scripts
- `results/`: generated metrics and tables
- `experiments/phase6_candidate/`: candidate extractor, tests, held-out runner
- `docs/`: reports and guides ([full README](./docs/full-readme.md))

## Run from repo root (Python 3.10+, stdlib only)
```bash
python -m src.audit_datasets
python -m src.validate_annotations
python -m src.evaluate_model
python -m experiments.phase6_candidate.run_candidate_experiment
python -m experiments.phase6_candidate.test_extractor
python -m experiments.phase6_candidate.run_heldout
```
Each script checks line-ending-normalized file hashes and exits non-zero on failure (`run_heldout` refuses until `data/heldout/` is filled).
