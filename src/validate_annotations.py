"""SkillLens Phase 4: Read-Only Ground-Truth Annotation Validator.

Validates `data/gold-standard-annotations.json` and
`data/gold-standard-annotations.csv` against `data/job-descriptions-tagged.csv`
(JD IDs, titles, descriptions only — never `model_tags`) and `data/skill-list.csv`.
Does not modify or silently repair any file.
"""

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
JD_CSV_PATH = REPO_ROOT / "data" / "job-descriptions-tagged.csv"
SKILLS_CSV_PATH = REPO_ROOT / "data" / "skill-list.csv"
ANNOTATIONS_JSON_PATH = REPO_ROOT / "data" / "gold-standard-annotations.json"
ANNOTATIONS_CSV_PATH = REPO_ROOT / "data" / "gold-standard-annotations.csv"

EXPECTED_SOURCE_SHA256 = {
    "job-descriptions-tagged.csv": "7822ec510c9fdc4435b7d29db01357386f4dfa125d86185485967b82b568867d",
    "skill-list.csv": "9f78f1822dce52cbe2492b54c70006fad7a77334e1b074411f4e28db982fcec2",
}
VALID_TIERS = {"required", "optional"}
VALID_BASES = {"explicit", "functional_entailment"}


# ============================================================
# SECTION 1: SOURCE INTEGRITY & INPUT LOADING
#
# Purpose:
# Verify that original source CSVs remain byte-for-byte unchanged
# and load model-blind JD text, the approved skill taxonomy, and
# both ground-truth annotation files in read-only mode.
# ============================================================

def check_source_integrity(errors: list[str]) -> None:
    """Verify SHA-256 digests of both original CSV datasets against Phase 2 baselines."""
    for path in (JD_CSV_PATH, SKILLS_CSV_PATH):
        if not path.is_file():
            errors.append(f"Missing required source file: {path.name}")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        expected = EXPECTED_SOURCE_SHA256[path.name]
        if digest != expected:
            errors.append(f"Source file SHA-256 mismatch for {path.name}: expected {expected}, got {digest}")


def load_inputs() -> tuple[dict[str, dict[str, str]], set[str], list[dict], list[dict[str, str]]]:
    """Load model-blind source JDs, approved skills, JSON annotations, and CSV annotations."""
    with JD_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        # Read only jd_id, title, and description to keep validation strictly model-blind
        jds = {r["jd_id"]: {"title": r["title"], "description": r["description"]} for r in csv.DictReader(fh)}

    with SKILLS_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        approved_skills = {r["skill"] for r in csv.DictReader(fh) if r["skill"].strip()}

    json_records = json.loads(ANNOTATIONS_JSON_PATH.read_text(encoding="utf-8"))
    with ANNOTATIONS_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        csv_records = list(csv.DictReader(fh))

    return jds, approved_skills, json_records, csv_records


# ============================================================
# SECTION 2: JSON ANNOTATION VALIDATION
#
# Purpose:
# Check all schema, coverage, taxonomy, duplicate, tier, basis,
# and verbatim evidence-traceability rules on the structured
# JSON ground-truth dataset without altering any data.
# ============================================================

def validate_json_records(
    json_records: list[dict], jds: dict[str, dict[str, str]], approved_skills: set[str], errors: list[str]
) -> None:
    """Validate JD coverage, taxonomy membership, tiers, bases, uniqueness, and evidence spans."""
    if not isinstance(json_records, list):
        errors.append("gold-standard-annotations.json root must be a list of JD records.")
        return

    observed_ids = [rec.get("jd_id") for rec in json_records]
    if len(json_records) != 50 or len(set(observed_ids)) != 50:
        errors.append(f"Expected 50 unique JD records in JSON, found {len(json_records)} total / {len(set(observed_ids))} unique.")

    dup_jds = sorted(k for k, c in Counter(observed_ids).items() if c > 1)
    if dup_jds:
        errors.append(f"Duplicate jd_id records in JSON: {dup_jds}")

    missing_jds = sorted(set(jds) - set(observed_ids))
    extra_jds = sorted(set(observed_ids) - set(jds))
    if missing_jds:
        errors.append(f"Missing expected JD IDs in JSON: {missing_jds}")
    if extra_jds:
        errors.append(f"Unexpected JD IDs in JSON: {extra_jds}")

    required_record_keys = {"jd_id", "gold_skills", "skill_annotations", "out_of_taxonomy_observations", "annotation_notes"}
    required_ann_keys = {"canonical_skill", "requirement_tier", "evidence_span", "annotation_basis"}

    for rec in json_records:
        jid = rec.get("jd_id", "<missing>")
        missing_keys = required_record_keys - set(rec.keys())
        if missing_keys:
            errors.append(f"{jid}: missing record keys {sorted(missing_keys)}")
            continue
        if jid not in jds:
            continue

        gold_skills = rec["gold_skills"]
        anns = rec["skill_annotations"]
        ann_skills = [a.get("canonical_skill") for a in anns]

        if len(gold_skills) != len(set(gold_skills)) or len(ann_skills) != len(set(ann_skills)):
            errors.append(f"{jid}: duplicate canonical skill detected within JD.")

        if gold_skills != ann_skills:
            errors.append(f"{jid}: gold_skills {gold_skills} does not match skill_annotations order/set {ann_skills}.")

        if not isinstance(rec["out_of_taxonomy_observations"], list):
            errors.append(f"{jid}: out_of_taxonomy_observations must be a list.")
        for oot in rec.get("out_of_taxonomy_observations", []):
            if oot in approved_skills:
                errors.append(f"{jid}: out_of_taxonomy_observations contains approved skill '{oot}'.")

        jd_title = jds[jid]["title"]
        jd_desc = jds[jid]["description"]

        for ann in anns:
            missing_ann = required_ann_keys - set(ann.keys())
            if missing_ann:
                errors.append(f"{jid}: annotation entry missing keys {sorted(missing_ann)}")
                continue

            skill = ann["canonical_skill"]
            tier = ann["requirement_tier"]
            span = ann["evidence_span"]
            basis = ann["annotation_basis"]

            if skill not in approved_skills:
                errors.append(f"{jid}: skill '{skill}' is not in data/skill-list.csv.")
            if tier not in VALID_TIERS:
                errors.append(f"{jid} ({skill}): invalid requirement_tier '{tier}'.")
            if basis not in VALID_BASES:
                errors.append(f"{jid} ({skill}): invalid annotation_basis '{basis}'.")
            if not isinstance(span, str) or not span.strip():
                errors.append(f"{jid} ({skill}): empty evidence_span.")
            elif span not in jd_desc and span not in jd_title:
                errors.append(f"{jid} ({skill}): evidence_span is not a verbatim substring of JD description or title: {span!r}")
            elif basis == "explicit" and skill not in span:
                errors.append(f"{jid} ({skill}): explicit annotation_basis but canonical skill string not found in evidence_span: {span!r}")


# ============================================================
# SECTION 3: CSV / JSON CONSISTENCY & SUMMARY REPORTING
#
# Purpose:
# Ensure the tabular `gold-standard-annotations.csv` export is
# 100% consistent with `gold-standard-annotations.json`, and
# report summary ground-truth statistics without computing model
# evaluation metrics.
# ============================================================

def validate_csv_consistency(json_records: list[dict], csv_records: list[dict[str, str]], errors: list[str]) -> None:
    """Verify that `gold-standard-annotations.csv` matches `gold-standard-annotations.json` row-for-row."""
    if len(csv_records) != len(json_records):
        errors.append(f"Row count mismatch between CSV ({len(csv_records)}) and JSON ({len(json_records)}).")
        return

    for rec, row in zip(json_records, csv_records):
        jid = rec["jd_id"]
        if row.get("jd_id") != jid:
            errors.append(f"Row order mismatch: JSON has {jid} where CSV has {row.get('jd_id')}.")
            continue

        csv_gold = row["gold_skills"].split("; ") if row["gold_skills"] else []
        csv_req = row["required_skills"].split("; ") if row["required_skills"] else []
        csv_opt = row["optional_skills"].split("; ") if row["optional_skills"] else []
        csv_ent = row["functional_entailment_skills"].split("; ") if row["functional_entailment_skills"] else []

        json_req = [a["canonical_skill"] for a in rec["skill_annotations"] if a["requirement_tier"] == "required"]
        json_opt = [a["canonical_skill"] for a in rec["skill_annotations"] if a["requirement_tier"] == "optional"]
        json_ent = [a["canonical_skill"] for a in rec["skill_annotations"] if a["annotation_basis"] == "functional_entailment"]

        if csv_gold != rec["gold_skills"]:
            errors.append(f"{jid}: CSV gold_skills does not match JSON gold_skills.")
        if csv_req != json_req or csv_opt != json_opt or csv_ent != json_ent:
            errors.append(f"{jid}: CSV tier/entailment columns do not match JSON skill_annotations.")
        if int(row["gold_skill_count"]) != len(rec["gold_skills"]):
            errors.append(f"{jid}: CSV gold_skill_count ({row['gold_skill_count']}) != {len(rec['gold_skills'])}.")


def main() -> int:
    """Run all read-only Phase 4 annotation validations and print summary statistics."""
    errors: list[str] = []
    check_source_integrity(errors)
    for path in (ANNOTATIONS_JSON_PATH, ANNOTATIONS_CSV_PATH):
        if not path.is_file():
            errors.append(f"Missing annotation file: {path.relative_to(REPO_ROOT).as_posix()}")
    if errors:
        for err in errors:
            print(f"VALIDATION ERROR: {err}", file=sys.stderr)
        return 1

    jds, approved_skills, json_records, csv_records = load_inputs()
    validate_json_records(json_records, jds, approved_skills, errors)
    validate_csv_consistency(json_records, csv_records, errors)
    check_source_integrity(errors)

    if errors:
        print(f"VALIDATION FAILED with {len(errors)} error(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    all_anns = [a for rec in json_records for a in rec["skill_annotations"]]
    unique_gold = {a["canonical_skill"] for a in all_anns}
    tier_counts = Counter(a["requirement_tier"] for a in all_anns)
    basis_counts = Counter(a["annotation_basis"] for a in all_anns)
    oot_count = sum(len(rec["out_of_taxonomy_observations"]) for rec in json_records)
    noted_jds = sum(1 for rec in json_records if rec["annotation_notes"].strip())

    print("=== SkillLens Phase 4 Annotation Validation: PASSED ===")
    print(f"- JDs annotated:                {len(json_records)} / {len(jds)} (JD001 to JD050)")
    print(f"- Total gold skill instances:   {len(all_anns)} (mean {len(all_anns) / len(json_records):.2f} per JD)")
    print(f"- Unique gold skills used:      {len(unique_gold)} / {len(approved_skills)} approved skills")
    print(f"- Requirement tiers:            required={tier_counts['required']}, optional={tier_counts['optional']}")
    print(f"- Annotation basis:             explicit={basis_counts['explicit']}, functional_entailment={basis_counts['functional_entailment']}")
    print(f"- Out-of-taxonomy observations: {oot_count}")
    print(f"- JDs with decision notes:      {noted_jds}")
    print("- Source CSV SHA-256 integrity: VERIFIED UNCHANGED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
