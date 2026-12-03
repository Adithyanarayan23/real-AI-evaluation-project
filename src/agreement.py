"""Second-rater agreement against the existing gold annotations.

Refuses to run unless `results/rater2.csv` exists (a human-filled copy of `results/rater2-blank.csv`).
Reports per-JD exact match, percent agreement on (jd, skill, tier) items, and Cohen's kappa for
presence/absence over all 54 skills x rated JDs, and lists every disagreement. Writes
`results/agreement_metrics.json`.

Usage:
    python src/agreement.py
"""

import argparse
import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_CSV_PATH = REPO_ROOT / "data" / "skill-list.csv"
GOLD_JSON_PATH = REPO_ROOT / "data" / "gold-standard-annotations.json"
DEFAULT_RATER_PATH = REPO_ROOT / "results" / "rater2.csv"
DEFAULT_OUT_PATH = REPO_ROOT / "results" / "agreement_metrics.json"
REQUIRED_COLUMNS = ["jd_id", "required_skills", "optional_skills"]


def parse_skill_cell(cell: str) -> list[str]:
    """Split a `;`-separated skill cell into stripped, non-empty names."""
    return [part.strip() for part in (cell or "").split(";") if part.strip()]


def load_rater(path: Path, taxonomy: dict[str, str], gold_ids: set[str]) -> tuple[dict[str, dict[str, str]], list[str]]:
    """Read the rater sheet into {jd_id: {skill: tier}} and return (items, errors)."""
    errors: list[str] = []
    items: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            return {}, [f"{path.name}: missing column(s) {missing}"]
        for row in reader:
            jid = (row.get("jd_id") or "").strip()
            if not jid:
                continue
            if jid not in gold_ids:
                errors.append(f"{jid}: not a JD in the gold annotations.")
                continue
            if jid in items:
                errors.append(f"{jid}: duplicate row.")
                continue
            required = parse_skill_cell(row.get("required_skills", ""))
            optional = parse_skill_cell(row.get("optional_skills", ""))
            if not required and not optional:
                errors.append(f"{jid}: both skill columns are empty (sheet not fully filled in).")
                continue
            tiers: dict[str, str] = {}
            for tier, cell_skills in (("required", required), ("optional", optional)):
                for raw in cell_skills:
                    canonical = taxonomy.get(raw.lower())
                    if canonical is None:
                        errors.append(f"{jid}: skill {raw!r} is not in the 54-skill taxonomy.")
                        continue
                    if canonical in tiers:
                        errors.append(f"{jid}: skill {canonical!r} listed more than once (or in both tiers).")
                        continue
                    tiers[canonical] = tier
            items[jid] = tiers
    if not items and not errors:
        errors.append(f"{path.name} has no rated JDs.")
    return items, errors


def cohens_kappa(both: int, rater_only: int, gold_only: int, neither: int) -> float | None:
    """Cohen's kappa for a 2x2 presence/absence table; None when chance agreement is 1."""
    n = both + rater_only + gold_only + neither
    observed = (both + neither) / n
    p_rater_yes = (both + rater_only) / n
    p_gold_yes = (both + gold_only) / n
    expected = p_rater_yes * p_gold_yes + (1 - p_rater_yes) * (1 - p_gold_yes)
    if expected >= 1.0:
        return None
    return (observed - expected) / (1 - expected)


def compute_agreement(rater: dict[str, dict[str, str]], gold: dict[str, dict[str, str]], taxonomy_size: int, n_skills: list[str]) -> dict:
    """Compare rater and gold on the rated JDs."""
    per_jd = []
    disagreements = []
    union_items = inter_items = 0
    shared_skills = tier_agree = 0
    both = rater_only = gold_only = neither = 0
    for jid in sorted(rater):
        r, g = rater[jid], gold[jid]
        r_items = {(s, t) for s, t in r.items()}
        g_items = {(s, t) for s, t in g.items()}
        union_items += len(r_items | g_items)
        inter_items += len(r_items & g_items)
        for skill in sorted(set(r) | set(g)):
            if skill in r and skill in g:
                shared_skills += 1
                if r[skill] == g[skill]:
                    tier_agree += 1
                else:
                    disagreements.append({"jd_id": jid, "skill": skill, "type": "tier_differs", "rater_tier": r[skill], "gold_tier": g[skill]})
            elif skill in r:
                disagreements.append({"jd_id": jid, "skill": skill, "type": "only_in_rater", "rater_tier": r[skill], "gold_tier": None})
            else:
                disagreements.append({"jd_id": jid, "skill": skill, "type": "only_in_gold", "rater_tier": None, "gold_tier": g[skill]})
        for skill in n_skills:
            in_r, in_g = skill in r, skill in g
            both += in_r and in_g
            rater_only += in_r and not in_g
            gold_only += in_g and not in_r
            neither += (not in_r) and (not in_g)
        per_jd.append({
            "jd_id": jid,
            "exact_match": r_items == g_items,
            "skills_match_ignoring_tier": set(r) == set(g),
            "n_rater": len(r),
            "n_gold": len(g),
        })
    kappa = cohens_kappa(both, rater_only, gold_only, neither)
    return {
        "n_jds": len(rater),
        "n_taxonomy_skills": taxonomy_size,
        "per_jd": per_jd,
        "jds_exact_match": sum(1 for row in per_jd if row["exact_match"]),
        "item_agreement_pct": round(100.0 * inter_items / union_items, 2) if union_items else 0.0,
        "item_agreement_definition": "|rater ∩ gold| / |rater ∪ gold| over (jd, skill, tier) items",
        "tier_agreement_among_shared_skills_pct": round(100.0 * tier_agree / shared_skills, 2) if shared_skills else 0.0,
        "presence_absence_table": {"both": both, "rater_only": rater_only, "gold_only": gold_only, "neither": neither},
        "cohens_kappa_presence_absence": round(kappa, 4) if kappa is not None else None,
        "disagreements": disagreements,
    }


def main(argv: list[str] | None = None) -> int:
    """Refuse without a filled rater sheet; otherwise compute and write agreement metrics."""
    parser = argparse.ArgumentParser(description="Second-rater agreement against existing gold.")
    parser.add_argument("--rater", type=Path, default=DEFAULT_RATER_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_PATH)
    args = parser.parse_args(argv)

    if not args.rater.is_file():
        rel_rater = args.rater.relative_to(REPO_ROOT).as_posix() if args.rater.is_relative_to(REPO_ROOT) else args.rater.name
        print(f"AGREEMENT NOT RUN: {rel_rater} is missing. A human rater must fill results/rater2-blank.csv "
              "and save it as results/rater2.csv.", file=sys.stderr)
        return 1

    with SKILLS_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        skills = sorted({row["skill"].strip() for row in csv.DictReader(fh) if row["skill"].strip()})
    taxonomy = {s.lower(): s for s in skills}
    gold_records = json.loads(GOLD_JSON_PATH.read_text(encoding="utf-8"))
    gold = {rec["jd_id"]: {a["canonical_skill"]: a["requirement_tier"] for a in rec["skill_annotations"]} for rec in gold_records}

    rater, errors = load_rater(args.rater, taxonomy, set(gold))
    if errors:
        print("AGREEMENT NOT RUN:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    result = compute_agreement(rater, gold, len(skills), skills)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")

    print(f"Rated JDs: {result['n_jds']} | exact-match JDs: {result['jds_exact_match']}/{result['n_jds']}")
    print(f"Item agreement (jd, skill, tier): {result['item_agreement_pct']}% | "
          f"tier agreement on shared skills: {result['tier_agreement_among_shared_skills_pct']}%")
    print(f"Cohen's kappa (presence/absence over {len(skills)} skills x {result['n_jds']} JDs): {result['cohens_kappa_presence_absence']}")
    for d in result["disagreements"]:
        print(f"  {d['type']:13} {d['jd_id']} {d['skill']} (rater={d['rater_tier']}, gold={d['gold_tier']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
