"""Create a blank second-rater sheet from a seeded random sample of JDs.

Writes `results/rater2-blank.csv` with `jd_id,title,description` and EMPTY `required_skills,optional_skills`
columns. The sheet contains no model tags and no gold labels. A human rater fills it in and saves it as
`results/rater2.csv`.

Usage:
    python src/make_rater_sheet.py
"""

import csv
import random
import sys
from pathlib import Path

try:
    from src.integrity import EXPECTED_SOURCE_SHA256, sha256_normalized
except ModuleNotFoundError:
    from integrity import EXPECTED_SOURCE_SHA256, sha256_normalized

REPO_ROOT = Path(__file__).resolve().parent.parent
JD_CSV_PATH = REPO_ROOT / "data" / "job-descriptions-tagged.csv"
OUT_PATH = REPO_ROOT / "results" / "rater2-blank.csv"

RANDOM_SEED = 20240611  # fixed so the sample is reproducible
SAMPLE_SIZE = 10
FIELDS = ["jd_id", "title", "description", "required_skills", "optional_skills"]


def sample_jd_ids(all_ids: list[str], size: int = SAMPLE_SIZE, seed: int = RANDOM_SEED) -> list[str]:
    """Return a seeded random sample of JD ids, sorted for stable output."""
    rng = random.Random(seed)
    return sorted(rng.sample(sorted(all_ids), size))


def main() -> int:
    """Write the blank rater sheet (jd_id, title, description only; no tags, no gold)."""
    if not JD_CSV_PATH.is_file():
        print(f"SHEET NOT CREATED: missing {JD_CSV_PATH.name}", file=sys.stderr)
        return 1
    if sha256_normalized(JD_CSV_PATH) != EXPECTED_SOURCE_SHA256[JD_CSV_PATH.name]:
        print("SHEET NOT CREATED: source CSV hash mismatch", file=sys.stderr)
        return 1

    with JD_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        rows = {row["jd_id"]: row for row in csv.DictReader(fh)}
    chosen = sample_jd_ids(list(rows))

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for jid in chosen:
            writer.writerow({
                "jd_id": jid,
                "title": rows[jid]["title"],
                "description": rows[jid]["description"],
                "required_skills": "",
                "optional_skills": "",
            })
    print(f"Wrote {OUT_PATH.relative_to(REPO_ROOT).as_posix()} with {len(chosen)} JDs (seed {RANDOM_SEED}): {', '.join(chosen)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
