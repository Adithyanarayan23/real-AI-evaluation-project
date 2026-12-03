# Second-Rater Guide

Purpose: measure how much a second person agrees with the existing gold labels on a small sample of JDs.

## What the rater receives
Give the rater **only**:
1. `results/rater2-blank.csv` (10 JDs: `jd_id`, `title`, `description`, and two empty columns)
2. `data/skill-list.csv` (the 54 allowed skills)
3. The short rules below

Do **not** show the rater `model_tags`, `data/gold-standard-annotations.*`, `results/labels.csv`, or any report.

## Short rules (from `evaluation/evaluation-rubric.md`)
- Use only skills from the 54-skill list, spelled as in the list. Skip anything not on the list (for example generic communication).
- Put a skill in `required_skills` if the description says the intern will use it or must know it.
- Put a skill in `optional_skills` if the description marks it as a bonus, nice to have, or "a plus".
- Do not take skills from the company name.
- Only add a skill that is not named if the stated duty cannot be done without it.
- Separate skills with `;` inside a cell. A skill goes in one column only.

## Who should rate
A different person is best. If no one else is available, re-label the sheet yourself after a gap of at least a week, **without looking at the gold labels**, and say in the write-up that the second rater is the same person (this measures consistency, not independent agreement).

## Steps
```bash
python -m src.make_rater_sheet      # writes results/rater2-blank.csv (fixed seed, 10 JDs)
# the rater fills the two skill columns and saves the file as results/rater2.csv
python -m src.agreement             # refuses to run if results/rater2.csv is missing
```
`src/agreement.py` reports per-JD exact match, percent agreement on (jd, skill, tier) items, Cohen's kappa for presence/absence over 54 skills x rated JDs, and every disagreement, and writes `results/agreement_metrics.json`. With 10 JDs the figures are noisy, so report counts too.
