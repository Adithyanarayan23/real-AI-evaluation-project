"""Held-out evaluation harness for the Phase 6 candidate extractor (general mode, dataset-specific rules OFF).

Humans supply `data/heldout/heldout-jds.csv` and `data/heldout/heldout-gold.csv`. This script never creates or
guesses labels. It refuses to run unless the inputs are present and valid, scores only the candidate (the baseline
model is not available for new JDs), and writes `results/heldout_metrics.json`. It does not read or write any
50-JD result file.

Usage:
    python experiments/phase6_candidate/run_heldout.py
"""

import argparse
import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

from experiments.phase6_candidate import run_candidate_experiment as cand
from src import evaluate_model as base_eval

DEFAULT_JDS = REPO_ROOT / "data" / "heldout" / "heldout-jds.csv"
DEFAULT_GOLD = REPO_ROOT / "data" / "heldout" / "heldout-gold.csv"
DEFAULT_OUT = REPO_ROOT / "results" / "heldout_metrics.json"

JDS_HEADER = ["jd_id", "title", "company", "description"]
GOLD_HEADER = ["jd_id", "skill", "tier"]
VALID_TIERS = {"required", "optional"}


def read_csv_rows(path: Path, expected_header: list[str], errors: list[str]) -> list[dict[str, str]]:
    """Read a CSV with an exact header; skip fully blank rows."""
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != expected_header:
            errors.append(f"{path.name}: header must be exactly {','.join(expected_header)} (found {reader.fieldnames}).")
            return []
        rows = []
        for row in reader:
            cleaned = {k: (v or "").strip() for k, v in row.items() if k is not None}
            if any(cleaned.values()):
                rows.append(cleaned)
        return rows


def load_and_validate(
    jds_path: Path, gold_path: Path, approved_skills: set[str], original_jds: dict[str, dict]
) -> tuple[list[dict], list[dict], list[str]]:
    """Load held-out files and return (jds, gold_rows, errors). Any error means the run must be refused."""
    errors: list[str] = []
    for path in (jds_path, gold_path):
        if not path.is_file():
            errors.append(f"Missing required file: {path}")
    if errors:
        return [], [], errors

    jds = read_csv_rows(jds_path, JDS_HEADER, errors)
    gold = read_csv_rows(gold_path, GOLD_HEADER, errors)
    if errors:
        return jds, gold, errors

    if len(jds) < 1:
        errors.append(f"{jds_path.name} has no rows; add held-out JDs before running.")
    jd_ids = [r["jd_id"] for r in jds]
    if len(set(jd_ids)) != len(jd_ids):
        errors.append("Duplicate jd_id values in held-out JDs.")
    original_descriptions = {r["description"].strip() for r in original_jds.values()}
    for r in jds:
        if not r["jd_id"] or not r["title"] or not r["description"]:
            errors.append(f"{r['jd_id'] or '<blank id>'}: jd_id, title and description are required.")
        if r["jd_id"] in original_jds:
            errors.append(f"{r['jd_id']}: id collides with an original 50-JD id; use a distinct id (e.g. H001).")
        if r["description"] in original_descriptions:
            errors.append(f"{r['jd_id']}: description is a verbatim copy of an original JD; it must be reworded.")

    if not gold:
        errors.append(f"{gold_path.name} has no rows; label gold BEFORE running.")
    jd_id_set = set(jd_ids)
    seen_pairs: set[tuple[str, str]] = set()
    for g in gold:
        if g["jd_id"] not in jd_id_set:
            errors.append(f"gold jd_id {g['jd_id']!r} does not exist in held-out JDs.")
        if g["skill"] not in approved_skills:
            errors.append(f"{g['jd_id']}: gold skill {g['skill']!r} is not in the 54-skill taxonomy (exact spelling required).")
        if g["tier"] not in VALID_TIERS:
            errors.append(f"{g['jd_id']}: tier {g['tier']!r} must be required or optional.")
        pair = (g["jd_id"], g["skill"])
        if pair in seen_pairs:
            errors.append(f"{g['jd_id']}: duplicate gold row for skill {g['skill']!r}.")
        seen_pairs.add(pair)
    unlabeled = sorted(jd_id_set - {g["jd_id"] for g in gold})
    if unlabeled:
        errors.append(f"Held-out JDs with no gold rows (label every JD before running): {unlabeled}")
    return jds, gold, errors


def score_heldout(jds: list[dict], gold: list[dict], run_inputs: tuple) -> dict:
    """Run the candidate extractor (rules OFF) on held-out JDs and compare with human gold."""
    config, approved_skills, alias_map, matcher = run_inputs
    gold_by_jd: dict[str, dict[str, str]] = {}
    for g in gold:
        gold_by_jd.setdefault(g["jd_id"], {})[g["skill"]] = g["tier"]

    tp = fp = fn = tier_correct = 0
    missed: list[dict] = []
    wrong: list[dict] = []
    tier_mismatches: list[dict] = []
    per_jd = []
    for jd in sorted(jds, key=lambda r: r["jd_id"]):
        raw = cand.extract_two_tier_raw(jd, matcher, config, use_dataset_specific_rules=False)
        val = cand.validate_structured_prediction(raw, jd["description"], approved_skills, alias_map, jd_title=jd["title"])
        pred_req, pred_opt = set(val["required_skills"]), set(val["optional_skills"])
        predicted = pred_req | pred_opt
        gold_tiers = gold_by_jd[jd["jd_id"]]
        gold_skills = set(gold_tiers)

        jd_tp = sorted(predicted & gold_skills)
        jd_fp = sorted(predicted - gold_skills)
        jd_fn = sorted(gold_skills - predicted)
        tp, fp, fn = tp + len(jd_tp), fp + len(jd_fp), fn + len(jd_fn)
        for skill in jd_tp:
            predicted_tier = "required" if skill in pred_req else "optional"
            if predicted_tier == gold_tiers[skill]:
                tier_correct += 1
            else:
                tier_mismatches.append({
                    "jd_id": jd["jd_id"], "skill": skill, "gold_tier": gold_tiers[skill], "predicted_tier": predicted_tier,
                })
        missed += [{"jd_id": jd["jd_id"], "skill": s, "gold_tier": gold_tiers[s]} for s in jd_fn]
        wrong += [{"jd_id": jd["jd_id"], "skill": s, "predicted_tier": "required" if s in pred_req else "optional"} for s in jd_fp]
        per_jd.append({"jd_id": jd["jd_id"], "tp": len(jd_tp), "fp": len(jd_fp), "fn": len(jd_fn),
                       "validation_status": val["validation_status"]})

    precision, recall, f1 = base_eval.safe_prf(tp, fp, fn)
    return {
        "scope": "candidate only (general mode, dataset_specific_rules OFF); out-of-sample for the candidate; baseline model not available",
        "n_jds": len(jds),
        "n_gold_items": len(gold),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "miss_rate": round(fn / (tp + fn), 4) if (tp + fn) else 0.0,
        "wrong_tag_rate": round(fp / (tp + fp), 4) if (tp + fp) else 0.0,
        "tier_accuracy_among_tp": round(tier_correct / tp, 4) if tp else 0.0,
        "missed_skills": missed,
        "wrong_skills": wrong,
        "tier_mismatches": tier_mismatches,
        "per_jd": per_jd,
    }


def main(argv: list[str] | None = None) -> int:
    """Validate human-provided held-out files, run the candidate, and write held-out metrics."""
    parser = argparse.ArgumentParser(description="Run the candidate extractor on human-labeled held-out JDs.")
    parser.add_argument("--jds", type=Path, default=DEFAULT_JDS)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    original_jds, approved_skills, alias_map, _ = base_eval.load_evaluation_inputs()
    jds, gold, errors = load_and_validate(args.jds, args.gold, approved_skills, original_jds)
    if errors:
        print("HELDOUT RUN REFUSED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    config = json.loads(cand.CONFIG_PATH.read_text(encoding="utf-8"))
    matcher = cand.build_taxonomy_matcher(approved_skills, alias_map)
    result = score_heldout(jds, gold, (config, approved_skills, alias_map, matcher))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(
        f"Held-out ({result['n_jds']} JDs): TP={result['tp']} FP={result['fp']} FN={result['fn']} "
        f"P={result['precision']:.4f} R={result['recall']:.4f} F1={result['f1']:.4f} "
        f"tier_acc={result['tier_accuracy_among_tp']:.4f}"
    )
    for item in result["missed_skills"]:
        print(f"  MISSED {item['jd_id']}: {item['skill']} (gold {item['gold_tier']})")
    for item in result["wrong_skills"]:
        print(f"  WRONG  {item['jd_id']}: {item['skill']} (predicted {item['predicted_tier']})")
    for item in result["tier_mismatches"]:
        print(f"  TIER   {item['jd_id']}: {item['skill']} gold={item['gold_tier']} predicted={item['predicted_tier']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
