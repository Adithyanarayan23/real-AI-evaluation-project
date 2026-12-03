# Held-Out Evaluation Guide

The 50-JD benchmark is in-sample for the candidate: its rules were designed after reading those JDs. This guide describes how **you** create an out-of-sample check. The scripts never create, guess or edit labels.

## What you provide
- `data/heldout/heldout-jds.csv` with columns `jd_id,title,company,description`
- `data/heldout/heldout-gold.csv` with columns `jd_id,skill,tier` (`tier` is `required` or `optional`; `skill` must be spelled exactly as in `data/skill-list.csv`)

Both files ship with a header only and no rows, so **out-of-sample performance remains untested** until you supply manually written JDs and independent gold annotations.

## How to write the JDs (aim for about 15)
1. **Reword the originals.** Start from an existing JD and change the sentence structure. Do not copy sentences. A verbatim copy of an original description is rejected.
2. **Vary the cues.** Replace the template phrases with synonyms, for example "extra credit", "ideally", "would be an advantage", "helpful but not required", "familiarity with X is welcome".
3. **Paraphrase some duties.** For one or two JDs, describe a skill only by what the person will do, so it is implied rather than named. These skills belong in the gold sheet but the regex extractor is expected to miss them.
4. **Use new ids** such as `H001`, `H002`. Ids that match `JD001`–`JD050` are rejected.
5. Use bullets, line breaks and different orderings in a few JDs.

## How to label
1. Label gold **before** running the script. Use the rules in `evaluation/evaluation-rubric.md`.
2. Include every skill the JD requires or invites, with its tier. Every JD needs at least one gold row.
3. **Never edit either sheet after seeing results.** If you find a labeling mistake, record it separately and report both results.

## Run
```bash
python -m experiments.phase6_candidate.run_heldout
```
The script refuses to run unless both files exist, there is at least one JD, every gold `jd_id` exists in the JD sheet, every gold skill is in the 54-skill taxonomy, and every tier is valid. It writes `results/heldout_metrics.json` and prints every missed skill, wrong skill and tier mismatch with its `jd_id`.

## How to read the result
- Only the candidate is run (general mode, `dataset_specific_rules` OFF). The baseline model is not available for new JDs, so there is no baseline comparison on this set.
- The result is out-of-sample for the candidate. A drop from the in-sample numbers is expected and should be reported as it is.
- Suggested targets from the write-up: missed-skill rate (`miss_rate`) under 10% and wrong-tag rate (`wrong_tag_rate`) under 10%.
- With about 15 JDs the numbers are noisy. Report counts, not just percentages.
