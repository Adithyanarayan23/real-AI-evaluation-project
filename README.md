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

## Run (Python 3.10+, stdlib only)
```bash
python src/audit_datasets.py
python src/validate_annotations.py
python src/evaluate_model.py
python experiments/phase6_candidate/run_candidate_experiment.py
python experiments/phase6_candidate/test_extractor.py
```
Each script checks line-ending-normalized file hashes and exits non-zero on failure.
