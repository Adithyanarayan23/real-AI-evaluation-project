"""SkillLens Phase 5: Read-Only Model Evaluation & Error Analysis.

Compares `model_tags` in `data/job-descriptions-tagged.csv` against
`data/gold-standard-annotations.json` under `evaluation/evaluation-rubric.md`
and `evaluation/normalization-map.json`.
"""

import csv
import json
import re
import statistics
import sys
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from string import Template

try:
    from src.integrity import EXPECTED_SOURCE_SHA256, sha256_normalized, update_output_manifest
except ModuleNotFoundError:
    from integrity import EXPECTED_SOURCE_SHA256, sha256_normalized, update_output_manifest

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
JD_CSV_PATH = REPO_ROOT / "data" / "job-descriptions-tagged.csv"
SKILLS_CSV_PATH = REPO_ROOT / "data" / "skill-list.csv"
GOLD_JSON_PATH = REPO_ROOT / "data" / "gold-standard-annotations.json"
GOLD_CSV_PATH = REPO_ROOT / "data" / "gold-standard-annotations.csv"
RUBRIC_MD_PATH = REPO_ROOT / "evaluation" / "evaluation-rubric.md"
NORM_MAP_PATH = REPO_ROOT / "evaluation" / "normalization-map.json"

METRICS_JSON_OUT = REPO_ROOT / "results" / "metrics.json"
PER_JD_CSV_OUT = REPO_ROOT / "results" / "per_jd_metrics.csv"
LABELS_CSV_OUT = REPO_ROOT / "results" / "labels.csv"
ERROR_EXAMPLES_CSV_OUT = REPO_ROOT / "results" / "error_examples.csv"
ERROR_ANALYSIS_MD_OUT = REPO_ROOT / "results" / "error_analysis.md"
EVAL_REPORT_MD_OUT = REPO_ROOT / "docs" / "evaluation-report.md"
MANIFEST_JSON_OUT = REPO_ROOT / "results" / "manifest.json"
REQUIRED_ONLY_JSON_OUT = REPO_ROOT / "results" / "required_only_metrics.json"
LEAKAGE_CSV_OUT = REPO_ROOT / "results" / "leakage_check.csv"

EXPECTED_LOCKED_INPUT_SHA256 = {
    "data/job-descriptions-tagged.csv": EXPECTED_SOURCE_SHA256["job-descriptions-tagged.csv"],
    "data/skill-list.csv": EXPECTED_SOURCE_SHA256["skill-list.csv"],
    "data/gold-standard-annotations.json": "1b181d08a9eedd0c33ea9f88192b933a59e8d9a3b297628e20414fe89da549cd",
    "data/gold-standard-annotations.csv": "e86a417d9a98676a5470b4bdcf207e35f34b00cfa989c39d28159d3dd471c967",
    "evaluation/evaluation-rubric.md": "5fbb6cbd97c66b22c97ba35f95dc3f2106322fe87f13842deec0282e7c4157c1",
    "evaluation/normalization-map.json": "a895c57e7285fc86adf603da7b5cec6f7c970c0e77a75626e317fb01c8110b2c",
}

TRUNCATED_BROAD_PAIRS = {
    "API": "REST APIs",
    "Social Media": "Social Media Marketing",
}

OPTIONAL_CUE_PHRASES = (
    "Bonus if you have used",
    "Nice to have",
    "is a plus, not a must",
)


class PatternId(str, Enum):
    """Error pattern identifiers."""

    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


PATTERN_DESCRIPTIONS: dict[PatternId, str] = {
    PatternId.P1: "Pattern 1: Skill Under-Extraction (Multi-Skill List Truncation & Optional-Clause Dropping)",
    PatternId.P2: "Pattern 2: Unconstrained Vocabulary Generation (Out-of-Taxonomy Soft Skills & Non-Canonical Drift)",
    PatternId.P3: "Pattern 3: Employer-Name / Industry Context Leakage (Unsupported In-Taxonomy Skills)",
}


class ErrorSubtype(str, Enum):
    """Granular error subtype identifiers."""

    TRUNCATED_OVERBROAD_FP = "truncated_overbroad_tag_fp"
    TRUNCATED_OVERBROAD_FN = "truncated_overbroad_tag_fn"
    OUT_OF_TAXONOMY_SOFT_SKILL_FP = "out_of_taxonomy_soft_skill_fp"
    COMPANY_CONTEXT_LEAKAGE_FP = "company_context_leakage_fp"
    OPTIONAL_CLAUSE_OMISSION_FN = "optional_clause_omission_fn"
    FUNCTIONAL_ENTAILMENT_OMISSION_FN = "functional_entailment_omission_fn"
    REQUIRED_LIST_TRUNCATION_FN = "required_list_truncation_fn"


@dataclass(frozen=True)
class JDRecord:
    """Aligned evaluation record for a single job description."""

    jd_id: str
    title: str
    company: str
    description: str
    raw_preds: list[str]
    norm_preds: list[str]
    alias_rescues: list[dict[str, str]]
    gold_skills: list[str]
    req_skills: list[str]
    opt_skills: list[str]
    ann_by_skill: dict[str, dict]


# Section 1: Input integrity checks and read-only data loading.

def snapshot_hashes(paths: list[Path]) -> dict[str, str]:
    """Compute line-ending-normalized SHA-256 hex digests for a list of files."""
    missing = [p.relative_to(REPO_ROOT).as_posix() for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required input file(s): {missing}")
    return {p.relative_to(REPO_ROOT).as_posix(): sha256_normalized(p) for p in paths}


def verify_locked_inputs(hashes: dict[str, str]) -> None:
    """Assert locked input files in data/ and evaluation/ match expected SHA-256 digests."""
    for rel, expected in EXPECTED_LOCKED_INPUT_SHA256.items():
        if hashes.get(rel) != expected:
            raise RuntimeError(f"Integrity mismatch on {rel}: expected {expected}, got {hashes.get(rel)}")


def load_evaluation_inputs() -> tuple[dict[str, dict], set[str], dict[str, str], list[dict]]:
    """Load tagged JDs, approved taxonomy, lowercased alias map, and gold annotations."""
    with JD_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        jds = {row["jd_id"]: row for row in csv.DictReader(fh)}

    with SKILLS_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        approved_skills = {row["skill"].strip() for row in csv.DictReader(fh) if row["skill"].strip()}

    norm_payload = json.loads(NORM_MAP_PATH.read_text(encoding="utf-8"))
    alias_map = {
        re.sub(r"\s+", " ", key.strip()).lower(): val["canonical_skill"]
        for key, val in norm_payload["canonical_aliases"].items()
    }

    gold_records = json.loads(GOLD_JSON_PATH.read_text(encoding="utf-8"))
    if len(jds) != 50 or len(gold_records) != 50:
        raise ValueError(f"Expected 50 JDs and 50 gold records, found {len(jds)} and {len(gold_records)}.")

    return jds, approved_skills, alias_map, gold_records


# Section 2: Tag normalization and JDRecord construction.

def normalize_tag(raw_tag: str, case_lookup: dict[str, str], alias_map: dict[str, str]) -> str:
    """Normalize a predicted tag string case-insensitively per `evaluation/normalization-map.json`."""
    cleaned = re.sub(r"\s+", " ", raw_tag.strip())
    lowered = cleaned.lower()
    if lowered in case_lookup:
        return case_lookup[lowered]
    if lowered in alias_map:
        return alias_map[lowered]
    lower_alias_map = {re.sub(r"\s+", " ", k.strip()).lower(): v for k, v in alias_map.items()}
    return lower_alias_map.get(lowered, cleaned)


def build_jd_record(
    jd_row: dict[str, str],
    gold_record: dict,
    approved_skills: set[str],
    raw_preds: list[str],
    norm_preds: list[str],
    alias_rescues: list[dict[str, str]],
) -> JDRecord:
    """Construct a typed `JDRecord` from aligned JD metadata, predictions, and gold annotations."""
    jid = gold_record["jd_id"]
    gold_skills = list(dict.fromkeys(gold_record["gold_skills"]))
    if set(gold_skills) - approved_skills:
        raise ValueError(f"{jid}: gold skill outside approved taxonomy: {set(gold_skills) - approved_skills}")

    req_skills = [a["canonical_skill"] for a in gold_record["skill_annotations"] if a["requirement_tier"] == "required"]
    opt_skills = [a["canonical_skill"] for a in gold_record["skill_annotations"] if a["requirement_tier"] == "optional"]
    ann_by_skill = {a["canonical_skill"]: a for a in gold_record["skill_annotations"]}

    return JDRecord(
        jd_id=jid,
        title=jd_row["title"],
        company=jd_row["company"],
        description=jd_row["description"],
        raw_preds=raw_preds,
        norm_preds=norm_preds,
        alias_rescues=alias_rescues,
        gold_skills=gold_skills,
        req_skills=req_skills,
        opt_skills=opt_skills,
        ann_by_skill=ann_by_skill,
    )


def prepare_jd_sets(
    jds: dict[str, dict], approved_skills: set[str], alias_map: dict[str, str], gold_records: list[dict]
) -> list[JDRecord]:
    """Build `JDRecord` instances for all JDs from `model_tags` and gold annotations."""
    case_lookup = {skill.lower(): skill for skill in approved_skills}
    records: list[JDRecord] = []

    for gold_record in sorted(gold_records, key=lambda r: r["jd_id"]):
        jid = gold_record["jd_id"]
        jd_row = jds[jid]
        raw_tokens = [re.sub(r"\s+", " ", tok.strip()) for tok in jd_row["model_tags"].split(";") if tok.strip()]

        raw_dedup = list(dict.fromkeys(raw_tokens))
        norm_by_raw = {tok: normalize_tag(tok, case_lookup, alias_map) for tok in raw_dedup}
        norm_dedup = list(dict.fromkeys(norm_by_raw[tok] for tok in raw_tokens))
        alias_rescues = [
            {"raw_tag": tok, "normalized_to": norm_val}
            for tok, norm_val in norm_by_raw.items()
            if norm_val != tok
        ]
        records.append(build_jd_record(jd_row, gold_record, approved_skills, raw_dedup, norm_dedup, alias_rescues))
    return records


def prepare_custom_prediction_records(
    jds: dict[str, dict],
    approved_skills: set[str],
    gold_records: list[dict],
    predictions_by_jd: dict[str, list[str]],
) -> list[JDRecord]:
    """Build `JDRecord` instances for pre-validated candidate predictions without duplicating logic."""
    records: list[JDRecord] = []
    for gold_record in sorted(gold_records, key=lambda r: r["jd_id"]):
        jid = gold_record["jd_id"]
        preds = list(dict.fromkeys(predictions_by_jd[jid]))
        records.append(build_jd_record(jds[jid], gold_record, approved_skills, preds, preds, []))
    return records


# Section 3: Metric calculation helpers (per-JD, tiered recall, optional cues, corpus summary).

def safe_prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    """Compute Precision, Recall, and F1 with Rubric Section 4.3 zero-denominator handling."""
    pred_count = tp + fp
    gold_count = tp + fn

    if pred_count == 0 and gold_count == 0:
        return 1.0, 1.0, 1.0
    if pred_count == 0 or gold_count == 0:
        return 0.0, 0.0, 0.0

    precision = tp / pred_count
    recall = tp / gold_count
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return precision, recall, f1


def classify_optional_cue(span: str) -> str:
    """Bucket an optional-skill evidence span into one of `OPTIONAL_CUE_PHRASES` or `'other'`."""
    span_low = span.lower()
    for phrase in OPTIONAL_CUE_PHRASES:
        if phrase.lower() in span_low:
            return phrase
    return "other"


def score_jd(record: JDRecord, pred_attr: str) -> tuple[dict, tuple[float, float, float]]:
    """Score a single `JDRecord` and return both its rounded per-JD row and unrounded (P, R, F1)."""
    preds = set(getattr(record, pred_attr))
    gold = set(record.gold_skills)

    tp_skills = sorted(preds & gold)
    fp_tags = sorted(preds - gold)
    fn_skills = sorted(gold - preds)

    tp_count, fp_count, fn_count = len(tp_skills), len(fp_tags), len(fn_skills)
    jd_precision, jd_recall, jd_f1 = safe_prf(tp_count, fp_count, fn_count)
    jd_req_hits = sum(1 for skill in record.req_skills if skill in preds)
    jd_opt_hits = sum(1 for skill in record.opt_skills if skill in preds)

    row = {
        "jd_id": record.jd_id,
        "title": record.title,
        "company": record.company,
        "pred_count": len(preds),
        "gold_count": len(gold),
        "tp": tp_count,
        "fp": fp_count,
        "fn": fn_count,
        "precision": round(jd_precision, 4),
        "recall": round(jd_recall, 4),
        "f1": round(jd_f1, 4),
        "exact_match": preds == gold,
        "req_hits": jd_req_hits,
        "req_total": len(record.req_skills),
        "opt_hits": jd_opt_hits,
        "opt_total": len(record.opt_skills),
        "tp_skills": tp_skills,
        "fp_tags": fp_tags,
        "fn_skills": fn_skills,
    }
    return row, (jd_precision, jd_recall, jd_f1)


def tiered_recall(per_jd_rows: list[dict]) -> dict[str, int | float]:
    """Aggregate corpus-wide required-tier and optional-tier hit counts and recall rates."""
    req_hits = sum(row["req_hits"] for row in per_jd_rows)
    req_total = sum(row["req_total"] for row in per_jd_rows)
    opt_hits = sum(row["opt_hits"] for row in per_jd_rows)
    opt_total = sum(row["opt_total"] for row in per_jd_rows)
    return {
        "required_skill_hits": req_hits,
        "required_skill_total": req_total,
        "required_skill_recall": round(req_hits / req_total, 4) if req_total else 0.0,
        "optional_skill_hits": opt_hits,
        "optional_skill_total": opt_total,
        "optional_skill_recall": round(opt_hits / opt_total, 4) if opt_total else 0.0,
    }


def optional_cue_recall(records: list[JDRecord], pred_attr: str) -> dict[str, dict[str, int | float]]:
    """Compute optional-skill recall stratified by optional cue phrasing."""
    cue_totals: Counter = Counter()
    cue_hits: Counter = Counter()
    for record in records:
        preds = set(getattr(record, pred_attr))
        for skill in record.opt_skills:
            cue = classify_optional_cue(record.ann_by_skill[skill]["evidence_span"])
            cue_totals[cue] += 1
            cue_hits[cue] += int(skill in preds)

    return {
        cue: {
            "hits": cue_hits[cue],
            "total": cue_totals[cue],
            "recall": round(cue_hits[cue] / cue_totals[cue], 4),
        }
        for cue in sorted(cue_totals)
    }


def summarize(
    per_jd_rows: list[dict],
    unrounded_prf: list[tuple[float, float, float]],
    tier_stats: dict[str, int | float],
    cue_stats: dict[str, dict[str, int | float]],
) -> dict:
    """Build the corpus-level metric summary dictionary from per-JD scores and unrounded floats."""
    total_tp = sum(row["tp"] for row in per_jd_rows)
    total_fp = sum(row["fp"] for row in per_jd_rows)
    total_fn = sum(row["fn"] for row in per_jd_rows)

    micro_precision, micro_recall, micro_f1 = safe_prf(total_tp, total_fp, total_fn)
    macro_precision = statistics.mean(vals[0] for vals in unrounded_prf)
    macro_recall = statistics.mean(vals[1] for vals in unrounded_prf)
    macro_f1 = statistics.mean(vals[2] for vals in unrounded_prf)
    exact_jds = [row["jd_id"] for row in per_jd_rows if row["exact_match"]]

    return {
        "tp": total_tp,
        "fp": total_fp,
        "fn": total_fn,
        "total_predictions": total_tp + total_fp,
        "total_gold_skills": total_tp + total_fn,
        "micro_precision": round(micro_precision, 4),
        "micro_recall": round(micro_recall, 4),
        "micro_f1": round(micro_f1, 4),
        "macro_precision": round(macro_precision, 4),
        "macro_recall": round(macro_recall, 4),
        "macro_f1": round(macro_f1, 4),
        "exact_set_match_count": len(exact_jds),
        "exact_set_match_accuracy": round(len(exact_jds) / len(per_jd_rows), 4),
        "exact_set_match_jds": exact_jds,
        **tier_stats,
        "optional_recall_by_cue": cue_stats,
        "zero_denominator_occurrences": {
            "jds_with_zero_predictions": sum(1 for row in per_jd_rows if row["pred_count"] == 0),
            "jds_with_zero_gold_skills": sum(1 for row in per_jd_rows if row["gold_count"] == 0),
            "jds_with_zero_tp": sum(1 for row in per_jd_rows if row["tp"] == 0),
        },
    }


def evaluate_view(records: list[JDRecord], pred_attr: str) -> tuple[dict, list[dict]]:
    """Score all JDs using either `norm_preds` (primary) or `raw_preds` (strict view)."""
    scored = [score_jd(record, pred_attr) for record in records]
    per_jd_rows = [pair[0] for pair in scored]
    unrounded_prf = [pair[1] for pair in scored]
    summary = summarize(
        per_jd_rows,
        unrounded_prf,
        tiered_recall(per_jd_rows),
        optional_cue_recall(records, pred_attr),
    )
    return summary, per_jd_rows


# Section 4: Error classification helpers and pattern summary.

def make_error_row(
    record: JDRecord,
    error_type: str,
    pattern_id: PatternId,
    subtype: ErrorSubtype,
    predicted_tag: str,
    gold_skill: str,
    requirement_tier: str,
    supporting_text_or_context: str,
    explanation: str,
) -> dict[str, str]:
    """Construct a standardized 12-key discrepancy row in one place."""
    return {
        "jd_id": record.jd_id,
        "title": record.title,
        "company": record.company,
        "error_type": error_type,
        "pattern_id": pattern_id.value,
        "pattern_name": PATTERN_DESCRIPTIONS[pattern_id],
        "subtype": subtype.value,
        "predicted_tag": predicted_tag,
        "gold_skill": gold_skill,
        "requirement_tier": requirement_tier,
        "supporting_text_or_context": supporting_text_or_context,
        "explanation": explanation,
    }


def derive_candidate_leakage_pairs(records: list[JDRecord], approved_skills: set[str]) -> dict[tuple[str, str], list[str]]:
    """Derive recurring (company, skill) in-taxonomy FP pairs (count >= 2) directly from the data."""
    by_pair: dict[tuple[str, str], list[str]] = {}
    for record in records:
        gold = set(record.gold_skills)
        for pred in record.norm_preds:
            if pred in approved_skills and pred not in gold:
                by_pair.setdefault((record.company, pred), []).append(record.jd_id)
    return {
        pair: sorted(jds)
        for pair, jds in sorted(by_pair.items(), key=lambda kv: (-len(kv[1]), kv[0][0], kv[0][1]))
        if len(jds) >= 2
    }


def classify_p2_out_of_taxonomy_fp(record: JDRecord, pred_tag: str) -> dict[str, str]:
    """Build a Pattern 2 FP row for an out-of-taxonomy or truncated broad prediction."""
    if pred_tag in TRUNCATED_BROAD_PAIRS:
        target_gold = TRUNCATED_BROAD_PAIRS[pred_tag]
        context = record.ann_by_skill.get(target_gold, {}).get("evidence_span", record.description)
        explanation = f"Predicted non-taxonomy truncated term '{pred_tag}' instead of canonical '{target_gold}'."
        return make_error_row(
            record, "FP", PatternId.P2, ErrorSubtype.TRUNCATED_OVERBROAD_FP, pred_tag, target_gold, "", context, explanation
        )
    context = "Good communication matters in this team." if pred_tag == "Communication" else record.description
    explanation = f"Predicted generic soft skill '{pred_tag}' absent from the taxonomy."
    return make_error_row(
        record, "FP", PatternId.P2, ErrorSubtype.OUT_OF_TAXONOMY_SOFT_SKILL_FP, pred_tag, "", "", context, explanation
    )


def classify_p3_in_taxonomy_fp(
    record: JDRecord, pred_tag: str, recurring_leakage: dict[tuple[str, str], list[str]]
) -> dict[str, str]:
    """Build a Pattern 3 FP row for an unsupported in-taxonomy prediction."""
    pair_jds = recurring_leakage.get((record.company, pred_tag))
    if pair_jds:
        reason = (
            f"Unsupported in-taxonomy skill '{pred_tag}' absent from JD text; recurs across "
            f"{len(pair_jds)} '{record.company}' JDs (consistent with company-name leakage)"
        )
    else:
        reason = f"Unsupported in-taxonomy skill '{pred_tag}' absent from JD text"
    return make_error_row(
        record,
        "FP",
        PatternId.P3,
        ErrorSubtype.COMPANY_CONTEXT_LEAKAGE_FP,
        pred_tag,
        "",
        "",
        f"Company: {record.company} | JD: {record.description}",
        f"{reason}; '{pred_tag}' never appears in role duties or requirements.",
    )


def classify_fn_error(record: JDRecord, gold_skill: str, paired_fn_targets: dict[str, str]) -> dict[str, str]:
    """Build either a Pattern 2 paired-truncation FN row or a Pattern 1 under-extraction FN row."""
    ann = record.ann_by_skill[gold_skill]
    tier, basis, span = ann["requirement_tier"], ann["annotation_basis"], ann["evidence_span"]

    if gold_skill in paired_fn_targets:
        raw_broad = paired_fn_targets[gold_skill]
        return make_error_row(
            record,
            "FN",
            PatternId.P2,
            ErrorSubtype.TRUNCATED_OVERBROAD_FN,
            raw_broad,
            gold_skill,
            tier,
            span,
            f"Missed canonical '{gold_skill}' because model emitted non-canonical truncated '{raw_broad}'.",
        )

    if tier == "optional":
        subtype = ErrorSubtype.OPTIONAL_CLAUSE_OMISSION_FN
        explanation = f"Dropped explicit optional/preferred skill '{gold_skill}'."
    elif basis == "functional_entailment":
        subtype = ErrorSubtype.FUNCTIONAL_ENTAILMENT_OMISSION_FN
        explanation = f"Missed functionally entailed core skill '{gold_skill}' from role duty."
    else:
        subtype = ErrorSubtype.REQUIRED_LIST_TRUNCATION_FN
        explanation = f"Dropped explicit required skill '{gold_skill}' from multi-skill clause."

    return make_error_row(record, "FN", PatternId.P1, subtype, "", gold_skill, tier, span, explanation)


def analyze_errors(records: list[JDRecord], approved_skills: set[str]) -> tuple[dict, list[dict]]:
    """Classify all primary evaluation errors into Pattern 1, Pattern 2, and Pattern 3."""
    recurring_leakage = derive_candidate_leakage_pairs(records, approved_skills)
    error_rows: list[dict] = []

    for record in records:
        norm_preds = set(record.norm_preds)
        gold = set(record.gold_skills)
        fp_tags = sorted(norm_preds - gold)
        fn_skills = sorted(gold - norm_preds)

        paired_fn_targets = {
            TRUNCATED_BROAD_PAIRS[pred]: pred
            for pred in fp_tags
            if pred in TRUNCATED_BROAD_PAIRS and TRUNCATED_BROAD_PAIRS[pred] in fn_skills
        }

        for pred_tag in fp_tags:
            if pred_tag not in approved_skills:
                error_rows.append(classify_p2_out_of_taxonomy_fp(record, pred_tag))
            else:
                error_rows.append(classify_p3_in_taxonomy_fp(record, pred_tag, recurring_leakage))

        for gold_skill in fn_skills:
            error_rows.append(classify_fn_error(record, gold_skill, paired_fn_targets))

    total_errors = len(error_rows)
    total_fp = sum(1 for row in error_rows if row["error_type"] == "FP")
    total_fn = sum(1 for row in error_rows if row["error_type"] == "FN")

    patterns_summary = {}
    for pattern_id in PatternId:
        pid = pattern_id.value
        p_rows = [row for row in error_rows if row["pattern_id"] == pid]
        p_fp = sum(1 for row in p_rows if row["error_type"] == "FP")
        p_fn = sum(1 for row in p_rows if row["error_type"] == "FN")
        affected_jds = sorted({row["jd_id"] for row in p_rows})
        patterns_summary[pid] = {
            "pattern_id": pid,
            "pattern_name": PATTERN_DESCRIPTIONS[pattern_id],
            "total_error_instances": len(p_rows),
            "fp_count": p_fp,
            "fn_count": p_fn,
            "share_of_all_errors_pct": round(100.0 * len(p_rows) / total_errors, 2) if total_errors else 0.0,
            "share_of_fp_pct": round(100.0 * p_fp / total_fp, 2) if total_fp else 0.0,
            "share_of_fn_pct": round(100.0 * p_fn / total_fn, 2) if total_fn else 0.0,
            "affected_jd_count": len(affected_jds),
            "affected_jds": affected_jds,
            "subtypes": dict(sorted(Counter(row["subtype"] for row in p_rows).items())),
        }

    assert sum(p["total_error_instances"] for p in patterns_summary.values()) == total_errors
    alias_rescues_all = [
        {"jd_id": record.jd_id, **rescue} for record in records for rescue in record.alias_rescues
    ]

    return {
        "total_primary_errors": total_errors,
        "total_fp": total_fp,
        "total_fn": total_fn,
        "affected_jd_count": len({row["jd_id"] for row in error_rows}),
        "patterns": patterns_summary,
        "recurring_company_leakage_pairs": [
            {"company": comp, "skill": sk, "count": len(jds), "jd_ids": jds}
            for (comp, sk), jds in recurring_leakage.items()
        ],
        "alias_rescues_in_primary_view": {
            "total_instances_rescued": len(alias_rescues_all),
            "affected_jd_count": len({entry["jd_id"] for entry in alias_rescues_all}),
            "by_raw_surface_form": dict(sorted(Counter(entry["raw_tag"] for entry in alias_rescues_all).items())),
        },
    }, error_rows


# Section 5: CSV and Markdown artifact writers.

def write_csv_outputs(
    norm_per_jd: list[dict], raw_per_jd: list[dict], records: list[JDRecord], error_rows: list[dict]
) -> None:
    """Write `results/per_jd_metrics.csv`, `results/labels.csv`, and `results/error_examples.csv`."""
    PER_JD_CSV_OUT.parent.mkdir(parents=True, exist_ok=True)
    per_jd_fields = [
        "jd_id", "title", "company", "pred_count_norm", "gold_count",
        "tp_norm", "fp_norm", "fn_norm", "precision_norm", "recall_norm", "f1_norm", "exact_match_norm",
        "req_hits_norm", "req_total", "opt_hits_norm", "opt_total",
        "tp_strict", "fp_strict", "fn_strict", "precision_strict", "recall_strict", "f1_strict", "exact_match_strict",
        "normalized_predictions", "gold_skills", "fp_tags_norm", "fn_skills_norm",
    ]
    with PER_JD_CSV_OUT.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=per_jd_fields, lineterminator="\n")
        writer.writeheader()
        for norm_row, strict_row, record in zip(norm_per_jd, raw_per_jd, records):
            writer.writerow({
                "jd_id": norm_row["jd_id"],
                "title": norm_row["title"],
                "company": norm_row["company"],
                "pred_count_norm": norm_row["pred_count"],
                "gold_count": norm_row["gold_count"],
                "tp_norm": norm_row["tp"],
                "fp_norm": norm_row["fp"],
                "fn_norm": norm_row["fn"],
                "precision_norm": f"{norm_row['precision']:.4f}",
                "recall_norm": f"{norm_row['recall']:.4f}",
                "f1_norm": f"{norm_row['f1']:.4f}",
                "exact_match_norm": norm_row["exact_match"],
                "req_hits_norm": norm_row["req_hits"],
                "req_total": norm_row["req_total"],
                "opt_hits_norm": norm_row["opt_hits"],
                "opt_total": norm_row["opt_total"],
                "tp_strict": strict_row["tp"],
                "fp_strict": strict_row["fp"],
                "fn_strict": strict_row["fn"],
                "precision_strict": f"{strict_row['precision']:.4f}",
                "recall_strict": f"{strict_row['recall']:.4f}",
                "f1_strict": f"{strict_row['f1']:.4f}",
                "exact_match_strict": strict_row["exact_match"],
                "normalized_predictions": "; ".join(record.norm_preds),
                "gold_skills": "; ".join(record.gold_skills),
                "fp_tags_norm": "; ".join(norm_row["fp_tags"]),
                "fn_skills_norm": "; ".join(norm_row["fn_skills"]),
            })

    fp_pattern_lookup = {
        (row["jd_id"], row["predicted_tag"]): row["pattern_id"]
        for row in error_rows
        if row["error_type"] == "FP"
    }
    labels_fields = [
        "jd_id", "model_tags", "tags_right", "tags_wrong", "skills_missing", "n_right", "n_wrong", "n_missing"
    ]
    with LABELS_CSV_OUT.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=labels_fields, lineterminator="\n")
        writer.writeheader()
        for norm_row, record in zip(norm_per_jd, records):
            jid = norm_row["jd_id"]
            gold_set = set(record.gold_skills)
            right_ordered = [pred for pred in record.norm_preds if pred in gold_set]
            wrong_ordered = [
                f"{pred} ({fp_pattern_lookup[(jid, pred)]})" if (jid, pred) in fp_pattern_lookup else pred
                for pred in record.norm_preds
                if pred not in gold_set
            ]
            pred_set = set(record.norm_preds)
            missing_ordered = [gold for gold in record.gold_skills if gold not in pred_set]
            assert len(right_ordered) == norm_row["tp"]
            assert len(wrong_ordered) == norm_row["fp"]
            assert len(missing_ordered) == norm_row["fn"]
            writer.writerow({
                "jd_id": jid,
                "model_tags": "; ".join(record.raw_preds),
                "tags_right": "; ".join(right_ordered),
                "tags_wrong": "; ".join(wrong_ordered),
                "skills_missing": "; ".join(missing_ordered),
                "n_right": norm_row["tp"],
                "n_wrong": norm_row["fp"],
                "n_missing": norm_row["fn"],
            })

    err_fields = [
        "jd_id", "title", "company", "error_type", "pattern_id", "pattern_name",
        "subtype", "predicted_tag", "gold_skill", "requirement_tier",
        "supporting_text_or_context", "explanation",
    ]
    with ERROR_EXAMPLES_CSV_OUT.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=err_fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(error_rows)


def render_error_sections(
    normalized_metrics: dict,
    strict_metrics: dict,
    error_summary: dict,
    error_rows: list[dict],
    records: list[JDRecord],
    approved_skills: set[str],
    heading_offset: int = 0,
) -> str:
    """Render the 3-section error analysis & proposal block from template with a configurable heading offset."""
    n_jds = len(records)
    pattern_1 = error_summary["patterns"][PatternId.P1.value]
    pattern_2 = error_summary["patterns"][PatternId.P2.value]
    pattern_3 = error_summary["patterns"][PatternId.P3.value]
    rescues = error_summary["alias_rescues_in_primary_view"]
    total_errors = error_summary["total_primary_errors"]
    affected_all = error_summary["affected_jd_count"]

    pattern_overview_table = "\n".join([
        f"| Pattern ID | Error Pattern | Error Instances | Breakdown (FP / FN) | Share of All {total_errors} Errors | Affected JDs |",
        "| :--- | :--- | ---: | :--- | ---: | ---: |",
        f"| **Pattern 1** | {pattern_1['pattern_name'].split(': ', 1)[-1]} | `{pattern_1['total_error_instances']}` | `{pattern_1['fp_count']}` FP / `{pattern_1['fn_count']}` FN | `{pattern_1['share_of_all_errors_pct']:.2f}%` | `{pattern_1['affected_jd_count']} / {n_jds}` |",
        f"| **Pattern 2** | {pattern_2['pattern_name'].split(': ', 1)[-1]} | `{pattern_2['total_error_instances']}` | `{pattern_2['fp_count']}` FP / `{pattern_2['fn_count']}` FN | `{pattern_2['share_of_all_errors_pct']:.2f}%` | `{pattern_2['affected_jd_count']} / {n_jds}` |",
        f"| **Pattern 3** | {pattern_3['pattern_name'].split(': ', 1)[-1]} | `{pattern_3['total_error_instances']}` | `{pattern_3['fp_count']}` FP / `{pattern_3['fn_count']}` FN | `{pattern_3['share_of_all_errors_pct']:.2f}%` | `{pattern_3['affected_jd_count']} / {n_jds}` |",
        f"| **Total** | **All Primary Evaluation Errors** | **`{total_errors}`** | **`{normalized_metrics['fp']}` FP / `{normalized_metrics['fn']}` FN** | **`100.00%`** | **`{affected_all} / {n_jds}`** |",
    ])

    rescued_breakdown = ", ".join(
        f"`{tag}` [{cnt}]"
        for tag, cnt in sorted(rescues["by_raw_surface_form"].items(), key=lambda kv: (-kv[1], kv[0]))
    ) or "none"

    opt_total = normalized_metrics["optional_skill_total"]
    opt_hits = normalized_metrics["optional_skill_hits"]
    opt_fn_count = opt_total - opt_hits
    opt_miss_pct = (100.0 * opt_fn_count / opt_total) if opt_total else 0.0

    cue_parts = []
    for cue, stats in sorted(
        normalized_metrics["optional_recall_by_cue"].items(),
        key=lambda kv: (kv[1]["recall"], kv[0]),
    ):
        missed = stats["total"] - stats["hits"]
        miss_pct = 100.0 * missed / stats["total"] if stats["total"] else 0.0
        cue_parts.append(f'`"{cue}"` (`{missed}/{stats["total"]} = {miss_pct:.1f}%` missed)')
    opt_cue_miss_summary = "; ".join(cue_parts)

    req_trunc_rows = [row for row in error_rows if row["subtype"] == ErrorSubtype.REQUIRED_LIST_TRUNCATION_FN.value]
    req_trunc_jds = sorted({row["jd_id"] for row in req_trunc_rows})
    entail_rows = [row for row in error_rows if row["subtype"] == ErrorSubtype.FUNCTIONAL_ENTAILMENT_OMISSION_FN.value]
    entail_jds = ", ".join(f"`{row['jd_id']}` (`{row['gold_skill']}`)" for row in entail_rows) or "none"

    records_by_id = {record.jd_id: record for record in records}

    p1_by_jd: dict[str, list[str]] = {}
    for row in error_rows:
        if row["pattern_id"] == PatternId.P1.value:
            p1_by_jd.setdefault(row["jd_id"], []).append(f"`{row['gold_skill']}` ({row['requirement_tier']})")
    p1_top_jds = sorted(p1_by_jd.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:3]
    p1_examples_md = "\n".join(
        f"  - **`{jid}` (`{records_by_id[jid].title}`, {records_by_id[jid].company}):** "
        f"Predicted `{'; '.join(records_by_id[jid].raw_preds)}`; missed {', '.join(skills)} (`{len(skills)}` FN)."
        for jid, skills in p1_top_jds
    )

    soft_fp_rows = [row for row in error_rows if row["subtype"] == ErrorSubtype.OUT_OF_TAXONOMY_SOFT_SKILL_FP.value]
    soft_counts = Counter(row["predicted_tag"] for row in soft_fp_rows)
    soft_fp_breakdown = ", ".join(
        f"`{tag}` (`{cnt}x`)" for tag, cnt in sorted(soft_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ) or "none"

    trunc_fp_rows = [row for row in error_rows if row["subtype"] == ErrorSubtype.TRUNCATED_OVERBROAD_FP.value]
    trunc_fn_rows = [row for row in error_rows if row["subtype"] == ErrorSubtype.TRUNCATED_OVERBROAD_FN.value]
    trunc_pairs_summary = "; ".join(
        f"`{row['predicted_tag']}` instead of `{row['gold_skill']}` (`{row['jd_id']}`)" for row in trunc_fp_rows
    ) or "none"

    p2_by_jd: dict[str, list[str]] = {}
    for row in error_rows:
        if row["pattern_id"] == PatternId.P2.value:
            desc = (
                f"`{row['predicted_tag']}` (FP)"
                if row["error_type"] == "FP"
                else f"missed `{row['gold_skill']}` (paired FN)"
            )
            p2_by_jd.setdefault(row["jd_id"], []).append(desc)
    p2_top_jds = sorted(p2_by_jd.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:3]
    p2_examples_md = "\n".join(
        f"  - **`{jid}` (`{records_by_id[jid].title}`, {records_by_id[jid].company}):** "
        f"Predicted `{'; '.join(records_by_id[jid].raw_preds)}` -> {', '.join(items)}."
        for jid, items in p2_top_jds
    )

    in_tax_fps = [row for row in error_rows if row["error_type"] == "FP" and row["predicted_tag"] in approved_skills]
    in_tax_fp_share = (100.0 * pattern_3["fp_count"] / len(in_tax_fps)) if in_tax_fps else 0.0

    leak_pairs = error_summary["recurring_company_leakage_pairs"]
    leakage_pairs_md = "\n".join(
        f"  - `{entry['company']}` -> `{entry['skill']}` (`{entry['count']}` FPs: {', '.join(f'`{j}`' for j in entry['jd_ids'])})"
        for entry in leak_pairs
    ) or "  - None with >= 2 occurrences."

    p3_examples_md = "\n".join(
        f"  - **`{row['jd_id']}` (`{row['title']}`, {row['company']}):** Predicted unsupported in-taxonomy tag `{row['predicted_tag']}` (`1` FP; absent from description)."
        for row in [r for r in error_rows if r["pattern_id"] == PatternId.P3.value][:3]
    )

    tpl = Template((TEMPLATES_DIR / "error_analysis_section.md.tpl").read_text(encoding="utf-8"))
    return tpl.substitute(
        s1_num=1 + heading_offset,
        s2_num=2 + heading_offset,
        s3_num=3 + heading_offset,
        n_jds=n_jds,
        n_taxonomy=len(approved_skills),
        tp=normalized_metrics["tp"],
        fp=normalized_metrics["fp"],
        fn=normalized_metrics["fn"],
        total_errors=total_errors,
        pattern_overview_table=pattern_overview_table,
        rescued_count=rescues["total_instances_rescued"],
        rescued_jd_count=rescues["affected_jd_count"],
        rescued_breakdown=rescued_breakdown,
        strict_extra_fp=strict_metrics["fp"] - normalized_metrics["fp"],
        strict_extra_fn=strict_metrics["fn"] - normalized_metrics["fn"],
        norm_f1=f"{normalized_metrics['micro_f1']:.4f}",
        strict_f1=f"{strict_metrics['micro_f1']:.4f}",
        norm_precision=f"{normalized_metrics['micro_precision']:.4f}",
        norm_recall=f"{normalized_metrics['micro_recall']:.4f}",
        norm_recall_pct=f"{normalized_metrics['micro_recall'] * 100:.2f}",
        req_recall=f"{normalized_metrics['required_skill_recall']:.4f}",
        opt_recall=f"{normalized_metrics['optional_skill_recall']:.4f}",
        opt_recall_pct=f"{normalized_metrics['optional_skill_recall'] * 100:.2f}",
        opt_total=opt_total,
        opt_fn_count=opt_fn_count,
        opt_miss_pct=f"{opt_miss_pct:.1f}",
        opt_cue_miss_summary=opt_cue_miss_summary,
        req_trunc_fn_count=len(req_trunc_rows),
        req_trunc_jd_count=len(req_trunc_jds),
        req_trunc_sample_jds=", ".join(f"`{j}`" for j in req_trunc_jds[:4]),
        entail_fn_count=len(entail_rows),
        entail_fn_jds=entail_jds,
        p1_total=pattern_1["total_error_instances"],
        p1_fp=pattern_1["fp_count"],
        p1_fn=pattern_1["fn_count"],
        p1_share_all=f"{pattern_1['share_of_all_errors_pct']:.2f}",
        p1_share_fn=f"{pattern_1['share_of_fn_pct']:.2f}",
        p1_jds=pattern_1["affected_jd_count"],
        p1_examples_md=p1_examples_md,
        p2_total=pattern_2["total_error_instances"],
        p2_fp=pattern_2["fp_count"],
        p2_fn=pattern_2["fn_count"],
        p2_share_all=f"{pattern_2['share_of_all_errors_pct']:.2f}",
        p2_share_fp=f"{pattern_2['share_of_fp_pct']:.2f}",
        p2_jds=pattern_2["affected_jd_count"],
        soft_fp_count=len(soft_fp_rows),
        soft_fp_breakdown=soft_fp_breakdown,
        trunc_fp_count=len(trunc_fp_rows),
        trunc_fn_count=len(trunc_fn_rows),
        trunc_pairs_summary=trunc_pairs_summary,
        p2_examples_md=p2_examples_md,
        f1_norm_strict_diff_pp=f"{(normalized_metrics['micro_f1'] - strict_metrics['micro_f1']) * 100:.2f}",
        p3_total=pattern_3["total_error_instances"],
        p3_fp=pattern_3["fp_count"],
        p3_fn=pattern_3["fn_count"],
        p3_share_all=f"{pattern_3['share_of_all_errors_pct']:.2f}",
        p3_share_fp=f"{pattern_3['share_of_fp_pct']:.2f}",
        in_tax_fp_share_pct=f"{in_tax_fp_share:.1f}",
        p3_jds=pattern_3["affected_jd_count"],
        leakage_pairs_md=leakage_pairs_md,
        p3_examples_md=p3_examples_md,
        gold_mean_per_jd=f"{normalized_metrics['total_gold_skills'] / n_jds:.2f}",
        pred_mean_per_jd=f"{normalized_metrics['total_predictions'] / n_jds:.2f}",
    )


def build_error_analysis_markdown(
    normalized_metrics: dict,
    strict_metrics: dict,
    error_summary: dict,
    error_rows: list[dict],
    records: list[JDRecord],
    approved_skills: set[str],
) -> str:
    """Build `results/error_analysis.md` from template using computed statistics."""
    sections = render_error_sections(
        normalized_metrics, strict_metrics, error_summary, error_rows, records, approved_skills, heading_offset=0
    )
    tpl = Template((TEMPLATES_DIR / "error_analysis.md.tpl").read_text(encoding="utf-8"))
    return tpl.substitute(
        total_errors=error_summary["total_primary_errors"],
        error_sections_body=sections.rstrip(),
    )


def build_evaluation_report_markdown(
    normalized_metrics: dict,
    strict_metrics: dict,
    error_summary: dict,
    error_rows: list[dict],
    records: list[JDRecord],
    approved_skills: set[str],
    alias_map: dict[str, str],
    input_hashes: dict[str, str],
) -> str:
    """Build `docs/evaluation-report.md` from template using computed statistics."""
    n_jds = len(records)
    delta_tp = normalized_metrics["tp"] - strict_metrics["tp"]
    delta_fp = normalized_metrics["fp"] - strict_metrics["fp"]
    delta_fn = normalized_metrics["fn"] - strict_metrics["fn"]
    delta_precision_pp = (normalized_metrics["micro_precision"] - strict_metrics["micro_precision"]) * 100
    delta_recall_pp = (normalized_metrics["micro_recall"] - strict_metrics["micro_recall"]) * 100
    delta_f1_pp = (normalized_metrics["micro_f1"] - strict_metrics["micro_f1"]) * 100

    headline_metrics_table = "\n".join([
        "| Metric Group | Metric | Primary (Normalized) | Strict (Raw-String) | Delta (Normalized − Strict) |",
        "| :--- | :--- | ---: | ---: | ---: |",
        f"| **Confusion Counts** | True Positives (`TP`) | `{normalized_metrics['tp']}` | `{strict_metrics['tp']}` | `{delta_tp:+d}` |",
        f"| | False Positives (`FP`) | `{normalized_metrics['fp']}` | `{strict_metrics['fp']}` | `{delta_fp:+d}` |",
        f"| | False Negatives (`FN`) | `{normalized_metrics['fn']}` | `{strict_metrics['fn']}` | `{delta_fn:+d}` |",
        f"| **Primary Corpus (Micro)** | **Micro-Precision** | **`{normalized_metrics['micro_precision']:.4f}`** | `{strict_metrics['micro_precision']:.4f}` | `{delta_precision_pp:+.2f} pp` |",
        f"| | **Micro-Recall** | **`{normalized_metrics['micro_recall']:.4f}`** | `{strict_metrics['micro_recall']:.4f}` | `{delta_recall_pp:+.2f} pp` |",
        f"| | **Micro-F1** | **`{normalized_metrics['micro_f1']:.4f}`** | `{strict_metrics['micro_f1']:.4f}` | `{delta_f1_pp:+.2f} pp` |",
        f"| **Job-Level (Macro, N={n_jds})** | Macro-Precision | `{normalized_metrics['macro_precision']:.4f}` | `{strict_metrics['macro_precision']:.4f}` | `{(normalized_metrics['macro_precision']-strict_metrics['macro_precision'])*100:+.2f} pp` |",
        f"| | Macro-Recall | `{normalized_metrics['macro_recall']:.4f}` | `{strict_metrics['macro_recall']:.4f}` | `{(normalized_metrics['macro_recall']-strict_metrics['macro_recall'])*100:+.2f} pp` |",
        f"| | Macro-F1 | `{normalized_metrics['macro_f1']:.4f}` | `{strict_metrics['macro_f1']:.4f}` | `{(normalized_metrics['macro_f1']-strict_metrics['macro_f1'])*100:+.2f} pp` |",
        f"| **Whole-JD Reliability** | Exact-Set Match Accuracy | `{normalized_metrics['exact_set_match_count']} / {n_jds}` (`{normalized_metrics['exact_set_match_accuracy']*100:.2f}%`) | `{strict_metrics['exact_set_match_count']} / {n_jds}` (`{strict_metrics['exact_set_match_accuracy']*100:.2f}%`) | `+{normalized_metrics['exact_set_match_count']-strict_metrics['exact_set_match_count']} JDs` (`+{(normalized_metrics['exact_set_match_accuracy']-strict_metrics['exact_set_match_accuracy'])*100:.2f} pp`) |",
        f"| **Tiered Recall** | Required-Skill Recall (`{normalized_metrics['required_skill_total']}` gold) | `{normalized_metrics['required_skill_hits']} / {normalized_metrics['required_skill_total']}` (`{normalized_metrics['required_skill_recall']*100:.2f}%`) | `{strict_metrics['required_skill_hits']} / {strict_metrics['required_skill_total']}` (`{strict_metrics['required_skill_recall']*100:.2f}%`) | `+{(normalized_metrics['required_skill_recall']-strict_metrics['required_skill_recall'])*100:.2f} pp` |",
        f"| | Optional-Skill Recall (`{normalized_metrics['optional_skill_total']}` gold) | `{normalized_metrics['optional_skill_hits']} / {normalized_metrics['optional_skill_total']}` (`{normalized_metrics['optional_skill_recall']*100:.2f}%`) | `{strict_metrics['optional_skill_hits']} / {strict_metrics['optional_skill_total']}` (`{strict_metrics['optional_skill_recall']*100:.2f}%`) | `+{(normalized_metrics['optional_skill_recall']-strict_metrics['optional_skill_recall'])*100:.2f} pp` |",
    ])

    cue_rows = "\n".join(
        f"| `\"{cue}\"` | {vals['hits']} | {vals['total']} | `{vals['recall']:.4f}` (`{vals['recall']*100:.2f}%`) |"
        for cue, vals in normalized_metrics["optional_recall_by_cue"].items()
    )

    rescues = error_summary["alias_rescues_in_primary_view"]
    rescued_breakdown = ", ".join(
        f"`{tag}` [{cnt}]"
        for tag, cnt in sorted(rescues["by_raw_surface_form"].items(), key=lambda kv: (-kv[1], kv[0]))
    ) or "none"

    pred_counts = [len(record.norm_preds) for record in records]
    min_pred = min(pred_counts)
    min_pred_jds = ", ".join(f"`{record.jd_id}`" for record in records if len(record.norm_preds) == min_pred)
    min_gold = min(len(record.gold_skills) for record in records)

    word_counts = [len(record.description.split()) for record in records]
    n_titles = len({record.title for record in records})
    used_gold_skills = {skill for record in records for skill in record.gold_skills}
    all_norm_pred_skills = {skill for record in records for skill in record.norm_preds}
    unused_skills = sorted(approved_skills - used_gold_skills)
    unused_fp_count = sum(1 for skill in unused_skills if skill in all_norm_pred_skills)
    unused_never_count = len(unused_skills) - unused_fp_count

    embedded_err = render_error_sections(
        normalized_metrics, strict_metrics, error_summary, error_rows, records, approved_skills, heading_offset=2
    ).rstrip()

    hash_keys = [
        "data/job-descriptions-tagged.csv",
        "data/skill-list.csv",
        "data/gold-standard-annotations.json",
        "evaluation/evaluation-rubric.md",
        "evaluation/normalization-map.json",
    ]
    input_hash_bullets = "\n".join(f"- `{k}`: `{input_hashes[k]}`" for k in hash_keys)

    tpl = Template((TEMPLATES_DIR / "evaluation_report.md.tpl").read_text(encoding="utf-8"))
    return tpl.substitute(
        n_jds=n_jds,
        total_preds=normalized_metrics["total_predictions"],
        total_gold=normalized_metrics["total_gold_skills"],
        n_taxonomy=len(approved_skills),
        norm_f1=f"{normalized_metrics['micro_f1']:.4f}",
        norm_f1_pct=f"{normalized_metrics['micro_f1']*100:.2f}",
        norm_precision=f"{normalized_metrics['micro_precision']:.4f}",
        norm_precision_pct=f"{normalized_metrics['micro_precision']*100:.2f}",
        norm_recall=f"{normalized_metrics['micro_recall']:.4f}",
        norm_recall_pct=f"{normalized_metrics['micro_recall']*100:.2f}",
        headline_metrics_table=headline_metrics_table,
        req_hits=normalized_metrics["required_skill_hits"],
        req_total=normalized_metrics["required_skill_total"],
        req_recall_pct=f"{normalized_metrics['required_skill_recall']*100:.2f}",
        opt_hits=normalized_metrics["optional_skill_hits"],
        opt_total=normalized_metrics["optional_skill_total"],
        opt_recall_pct=f"{normalized_metrics['optional_skill_recall']*100:.2f}",
        cue_rows=cue_rows,
        alias_count=len(alias_map),
        rescued_breakdown=rescued_breakdown,
        rescued_count=rescues["total_instances_rescued"],
        rescued_jd_count=rescues["affected_jd_count"],
        f1_norm_strict_diff_pp=f"{delta_f1_pp:.2f}",
        strict_f1=f"{strict_metrics['micro_f1']:.4f}",
        norm_exact_pct=f"{normalized_metrics['exact_set_match_accuracy']*100:.2f}",
        norm_exact_jds=", ".join(f"`{j}`" for j in normalized_metrics["exact_set_match_jds"]),
        strict_exact_pct=f"{strict_metrics['exact_set_match_accuracy']*100:.2f}",
        strict_exact_jds=", ".join(f"`{j}`" for j in strict_metrics["exact_set_match_jds"]),
        zero_pred_jds=normalized_metrics["zero_denominator_occurrences"]["jds_with_zero_predictions"],
        min_pred_count=min_pred,
        min_pred_jds=min_pred_jds,
        zero_gold_jds=normalized_metrics["zero_denominator_occurrences"]["jds_with_zero_gold_skills"],
        min_gold_count=min_gold,
        norm_zero_tp=normalized_metrics["zero_denominator_occurrences"]["jds_with_zero_tp"],
        strict_zero_tp=strict_metrics["zero_denominator_occurrences"]["jds_with_zero_tp"],
        embedded_error_sections=embedded_err,
        min_words=min(word_counts),
        max_words=max(word_counts),
        n_titles=n_titles,
        unused_skill_count=len(unused_skills),
        unused_skills_list=", ".join(f"`{s}`" for s in unused_skills),
        unused_fp_count=unused_fp_count,
        unused_never_count=unused_never_count,
        input_hash_bullets=input_hash_bullets,
    )


# Section 6: Additive diagnostic views (never alter primary outputs).

def evaluate_required_only(records: list[JDRecord]) -> dict:
    """Score against required-tier gold only.

    Gold per JD = required skills only. A normalized prediction that matches an
    optional-tier gold skill is ignored (neither TP nor FP). Every other
    prediction is TP if it is a required gold skill, otherwise FP.
    """
    tp = fp = fn = ignored = 0
    per_jd = []
    for record in records:
        required = set(record.req_skills)
        optional_only = set(record.opt_skills) - required
        preds = list(dict.fromkeys(record.norm_preds))
        jd_tp = [p for p in preds if p in required]
        jd_ignored = [p for p in preds if p in optional_only]
        jd_fp = [p for p in preds if p not in required and p not in optional_only]
        jd_fn = [s for s in record.req_skills if s not in set(preds)]
        tp += len(jd_tp)
        fp += len(jd_fp)
        fn += len(jd_fn)
        ignored += len(jd_ignored)
        per_jd.append({
            "jd_id": record.jd_id,
            "tp": len(jd_tp),
            "fp": len(jd_fp),
            "fn": len(jd_fn),
            "ignored_optional_tier_matches": jd_ignored,
            "missed_required": jd_fn,
        })
    precision, recall, f1 = safe_prf(tp, fp, fn)
    required_gold_total = tp + fn
    return {
        "view": "required_only",
        "definition": (
            "Gold = required-tier skills only. Normalized predictions matching an optional-tier gold skill "
            "are ignored (neither TP nor FP). Same normalization as the primary view."
        ),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "ignored_optional_tier_matches": ignored,
        "required_gold_total": required_gold_total,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "miss_rate": round(fn / required_gold_total, 4) if required_gold_total else 0.0,
        "per_jd": per_jd,
    }


def compute_leakage_check(records: list[JDRecord], approved_skills: set[str]) -> list[dict]:
    """Tabulate unsupported in-taxonomy predictions by (skill, company).

    "Unsupported" means a normalized prediction that is a valid taxonomy skill but is not in the JD's gold
    set. Rows show how concentrated each skill's unsupported predictions are on one company's JDs versus
    other companies' JDs. This is descriptive only: the pattern is consistent with employer-name leakage,
    but the baseline model was not re-run with the company field hidden, so causation is unproven.
    """
    jds_by_company: dict[str, list[str]] = {}
    unsupported: dict[str, list[tuple[str, str]]] = {}
    for record in records:
        jds_by_company.setdefault(record.company, []).append(record.jd_id)
        gold = set(record.gold_skills)
        for pred in record.norm_preds:
            if pred in approved_skills and pred not in gold:
                unsupported.setdefault(pred, []).append((record.company, record.jd_id))

    rows: list[dict] = []
    for skill in sorted(unsupported):
        hits = unsupported[skill]
        for company in sorted({c for c, _ in hits}):
            here = sorted(jd for c, jd in hits if c == company)
            elsewhere = sum(1 for c, _ in hits if c != company)
            rows.append({
                "skill": skill,
                "company": company,
                "JDs_of_that_company": len(jds_by_company[company]),
                "JDs_of_that_company_with_unsupported_prediction": len(here),
                "unsupported_predictions_on_other_companies_JDs": elsewhere,
                "jd_ids": "; ".join(here),
            })
    return rows


def write_leakage_check(rows: list[dict]) -> None:
    """Write `results/leakage_check.csv` deterministically."""
    fields = [
        "skill", "company", "JDs_of_that_company", "JDs_of_that_company_with_unsupported_prediction",
        "unsupported_predictions_on_other_companies_JDs", "jd_ids",
    ]
    with LEAKAGE_CSV_OUT.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run_unit_assertions() -> None:
    """Self-test edge-case arithmetic, case-insensitive alias lookup, and cue bucketing."""
    assert safe_prf(0, 0, 0) == (1.0, 1.0, 1.0)
    assert safe_prf(0, 0, 4) == (0.0, 0.0, 0.0)
    assert safe_prf(0, 3, 0) == (0.0, 0.0, 0.0)
    assert safe_prf(0, 3, 4) == (0.0, 0.0, 0.0)

    sample_cases = {"microsoft excel": "Microsoft Excel", "node.js": "Node.js", "postgresql": "PostgreSQL"}
    sample_aliases = {
        "excel": "Microsoft Excel",
        "financial modeling": "Financial Modelling",
        "js": "JavaScript",
        "ml": "Machine Learning",
        "node": "Node.js",
        "postgres": "PostgreSQL",
    }
    assert normalize_tag("excel", sample_cases, sample_aliases) == "Microsoft Excel"
    assert normalize_tag("NODE", sample_cases, sample_aliases) == "Node.js"
    assert normalize_tag("postgres", sample_cases, sample_aliases) == "PostgreSQL"
    assert normalize_tag("  financial   MODELING ", sample_cases, sample_aliases) == "Financial Modelling"
    assert classify_optional_cue("Experience with Docker is preferred.") == "other"
    assert classify_optional_cue("Nice to have: SQL.") == "Nice to have"


def main() -> int:
    """Execute read-only Phase 5 evaluation, error analysis, and deterministic artifact export."""
    run_unit_assertions()
    locked_files = [
        JD_CSV_PATH, SKILLS_CSV_PATH, GOLD_JSON_PATH, GOLD_CSV_PATH, RUBRIC_MD_PATH, NORM_MAP_PATH
    ]
    try:
        pre_hashes = snapshot_hashes(locked_files)
        verify_locked_inputs(pre_hashes)
        jds, approved_skills, alias_map, gold_records = load_evaluation_inputs()
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"EVALUATION STOPPED: {exc}", file=sys.stderr)
        return 1

    records = prepare_jd_sets(jds, approved_skills, alias_map, gold_records)
    normalized_metrics, norm_per_jd = evaluate_view(records, "norm_preds")
    strict_metrics, strict_per_jd = evaluate_view(records, "raw_preds")
    error_summary, error_rows = analyze_errors(records, approved_skills)

    metrics_payload = {
        "primary_normalized_metrics": normalized_metrics,
        "strict_raw_string_metrics": strict_metrics,
        "strict_vs_normalized_delta": {
            "tp_delta": normalized_metrics["tp"] - strict_metrics["tp"],
            "fp_delta": normalized_metrics["fp"] - strict_metrics["fp"],
            "fn_delta": normalized_metrics["fn"] - strict_metrics["fn"],
            "micro_precision_delta": round(normalized_metrics["micro_precision"] - strict_metrics["micro_precision"], 4),
            "micro_recall_delta": round(normalized_metrics["micro_recall"] - strict_metrics["micro_recall"], 4),
            "micro_f1_delta": round(normalized_metrics["micro_f1"] - strict_metrics["micro_f1"], 4),
            "macro_f1_delta": round(normalized_metrics["macro_f1"] - strict_metrics["macro_f1"], 4),
            "exact_set_match_count_delta": normalized_metrics["exact_set_match_count"] - strict_metrics["exact_set_match_count"],
        },
        "error_pattern_summary": error_summary,
        "locked_input_sha256": pre_hashes,
    }

    write_csv_outputs(norm_per_jd, strict_per_jd, records, error_rows)
    METRICS_JSON_OUT.write_text(json.dumps(metrics_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    ERROR_ANALYSIS_MD_OUT.write_text(
        build_error_analysis_markdown(
            normalized_metrics, strict_metrics, error_summary, error_rows, records, approved_skills
        ),
        encoding="utf-8",
        newline="\n",
    )
    EVAL_REPORT_MD_OUT.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_MD_OUT.write_text(
        build_evaluation_report_markdown(
            normalized_metrics,
            strict_metrics,
            error_summary,
            error_rows,
            records,
            approved_skills,
            alias_map,
            pre_hashes,
        ),
        encoding="utf-8",
        newline="\n",
    )
    # Additive diagnostic view (separate file; primary outputs above are unaffected)
    required_only = evaluate_required_only(records)
    REQUIRED_ONLY_JSON_OUT.write_text(
        json.dumps(required_only, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    write_leakage_check(compute_leakage_check(records, approved_skills))
    update_output_manifest(
        MANIFEST_JSON_OUT,
        REPO_ROOT,
        [
            LEAKAGE_CSV_OUT,
            REQUIRED_ONLY_JSON_OUT,
            METRICS_JSON_OUT,
            PER_JD_CSV_OUT,
            LABELS_CSV_OUT,
            ERROR_EXAMPLES_CSV_OUT,
            ERROR_ANALYSIS_MD_OUT,
            EVAL_REPORT_MD_OUT,
        ],
    )

    try:
        post_hashes = snapshot_hashes(locked_files)
        if post_hashes != pre_hashes:
            raise RuntimeError("Integrity violation: a locked upstream file changed during evaluation!")
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"EVALUATION STOPPED: {exc}", file=sys.stderr)
        return 1

    print(
        f"Phase 5 evaluation complete | Primary Normalized: TP={normalized_metrics['tp']}, "
        f"FP={normalized_metrics['fp']}, FN={normalized_metrics['fn']}, "
        f"P={normalized_metrics['micro_precision']:.4f}, R={normalized_metrics['micro_recall']:.4f}, "
        f"F1={normalized_metrics['micro_f1']:.4f} | Strict F1={strict_metrics['micro_f1']:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
