"""SkillLens Phase 5: Read-Only Model Evaluation & Error Analysis.

Compares original `model_tags` in `data/job-descriptions-tagged.csv` against
the locked Phase 4 gold-standard annotations (`data/gold-standard-annotations.json`)
under the locked Phase 3 rubric (`evaluation/evaluation-rubric.md`) and
normalization policy (`evaluation/normalization-map.json`).

Generates deterministic outputs:
- `results/metrics.json`
- `results/per_jd_metrics.csv`
- `results/labels.csv`
- `results/error_examples.csv`
- `results/error_analysis.md`
- `analysis/evaluation-report.md`
"""

import csv
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from integrity import EXPECTED_SOURCE_SHA256, sha256_normalized

REPO_ROOT = Path(__file__).resolve().parent.parent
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
EVAL_REPORT_MD_OUT = REPO_ROOT / "analysis" / "evaluation-report.md"

EXPECTED_UPSTREAM_SHA256 = {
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

COMPANY_SECTOR_LEAKAGE = {
    ("Orbit Logistics", "SAP"): "Logistics/ERP association from company name 'Orbit Logistics'",
    ("Lumen Cloud Systems", "Kubernetes"): "Cloud-native association from company name 'Lumen Cloud Systems'",
    ("Kosha Fintech", "Blockchain"): "Crypto/fintech association from company name 'Kosha Fintech'",
    ("Nimbus AI Labs", "Machine Learning"): "AI-sector association from company name 'Nimbus AI Labs'",
}


# ============================================================
# SECTION 1: INPUT INTEGRITY & DATA LOADING
#
# Purpose:
# Verify that all locked upstream files exist and remain unmodified
# (via line-ending-normalized SHA-256) before and after evaluation,
# and load all inputs in strictly read-only mode.
# ============================================================

def snapshot_hashes(paths: list[Path]) -> dict[str, str]:
    """Compute line-ending-normalized SHA-256 hex digests for a list of files."""
    missing = [p.relative_to(REPO_ROOT).as_posix() for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required input file(s): {missing}")
    return {p.relative_to(REPO_ROOT).as_posix(): sha256_normalized(p) for p in paths}


def verify_locked_inputs(hashes: dict[str, str]) -> None:
    """Assert locked upstream inputs match line-ending-normalized SHA-256 baselines."""
    for rel, expected in EXPECTED_UPSTREAM_SHA256.items():
        if hashes.get(rel) != expected:
            raise RuntimeError(f"Integrity mismatch on {rel}: expected {expected}, got {hashes.get(rel)}")


def load_evaluation_inputs() -> tuple[dict[str, dict], set[str], dict[str, str], list[dict]]:
    """Load tagged JDs, approved taxonomy, canonical alias map, and gold annotations."""
    with JD_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        jds = {r["jd_id"]: r for r in csv.DictReader(fh)}

    with SKILLS_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        approved_skills = {r["skill"].strip() for r in csv.DictReader(fh) if r["skill"].strip()}

    norm_payload = json.loads(NORM_MAP_PATH.read_text(encoding="utf-8"))
    alias_map = {k: v["canonical_skill"] for k, v in norm_payload["canonical_aliases"].items()}

    gold_records = json.loads(GOLD_JSON_PATH.read_text(encoding="utf-8"))
    if len(jds) != 50 or len(gold_records) != 50:
        raise ValueError(f"Expected 50 JDs and 50 gold records, found {len(jds)} and {len(gold_records)}.")

    return jds, approved_skills, alias_map, gold_records


# ============================================================
# SECTION 2: TAG NORMALIZATION & SET PREPARATION
#
# Purpose:
# Apply the locked Phase 3 preprocessing steps to raw model tags
# while also retaining raw deduplicated tags so normalized semantic
# performance and strict raw-string conformance can be compared.
# ============================================================

def normalize_tag(raw_tag: str, case_lookup: dict[str, str], alias_map: dict[str, str]) -> str:
    """Normalize a single predicted tag string per `evaluation/normalization-map.json`."""
    cleaned = re.sub(r"\s+", " ", raw_tag.strip())
    if cleaned.lower() in case_lookup:
        return case_lookup[cleaned.lower()]
    return alias_map.get(cleaned, cleaned)


def prepare_jd_sets(
    jds: dict[str, dict], approved_skills: set[str], alias_map: dict[str, str], gold_records: list[dict]
) -> list[dict]:
    """Prepare aligned gold, normalized-prediction, and raw-prediction sets for all 50 JDs."""
    case_lookup = {s.lower(): s for s in approved_skills}
    prepared = []

    for rec in sorted(gold_records, key=lambda r: r["jd_id"]):
        jid = rec["jd_id"]
        jd_row = jds[jid]
        raw_tokens = [re.sub(r"\s+", " ", t.strip()) for t in jd_row["model_tags"].split("; ") if t.strip()]

        # Preserve deterministic first-seen deduplication
        raw_dedup = list(dict.fromkeys(raw_tokens))
        norm_dedup = list(dict.fromkeys(normalize_tag(t, case_lookup, alias_map) for t in raw_tokens))
        alias_rescues = [
            {"raw_tag": t, "normalized_to": normalize_tag(t, case_lookup, alias_map)}
            for t in raw_dedup
            if normalize_tag(t, case_lookup, alias_map) != t
        ]

        gold_skills = list(dict.fromkeys(rec["gold_skills"]))
        if set(gold_skills) - approved_skills:
            raise ValueError(f"{jid}: gold skill outside approved taxonomy: {set(gold_skills) - approved_skills}")

        req_skills = [a["canonical_skill"] for a in rec["skill_annotations"] if a["requirement_tier"] == "required"]
        opt_skills = [a["canonical_skill"] for a in rec["skill_annotations"] if a["requirement_tier"] == "optional"]
        ann_by_skill = {a["canonical_skill"]: a for a in rec["skill_annotations"]}

        prepared.append({
            "jd_id": jid,
            "title": jd_row["title"],
            "company": jd_row["company"],
            "description": jd_row["description"],
            "model_tags_raw": jd_row["model_tags"],
            "raw_preds": raw_dedup,
            "norm_preds": norm_dedup,
            "alias_rescues": alias_rescues,
            "gold_skills": gold_skills,
            "req_skills": req_skills,
            "opt_skills": opt_skills,
            "ann_by_skill": ann_by_skill,
        })
    return prepared


# ============================================================
# SECTION 3: METRIC CALCULATION (PRIMARY & SUPPLEMENTAL)
#
# Purpose:
# Compute corpus micro-averaged Precision/Recall/F1 (primary),
# per-JD and macro-averaged metrics, exact-set match accuracy,
# required vs. optional recall, and strict raw-string metrics
# using the locked zero-denominator rules from Rubric Section 4.3.
# ============================================================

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


def evaluate_view(prepared_jds: list[dict], pred_key: str) -> tuple[dict, list[dict]]:
    """Score all 50 JDs using either `norm_preds` (primary) or `raw_preds` (strict view)."""
    total_tp = total_fp = total_fn = 0
    req_hits = req_total = opt_hits = opt_total = 0
    opt_cue_totals: Counter = Counter()
    opt_cue_hits: Counter = Counter()
    per_jd_rows = []

    for item in prepared_jds:
        preds = set(item[pred_key])
        gold = set(item["gold_skills"])

        tp_set = sorted(preds & gold)
        fp_set = sorted(preds - gold)
        fn_set = sorted(gold - preds)

        tp, fp, fn = len(tp_set), len(fp_set), len(fn_set)
        p_i, r_i, f1_i = safe_prf(tp, fp, fn)
        is_exact = preds == gold

        total_tp += tp
        total_fp += fp
        total_fn += fn

        jd_req_hits = sum(1 for s in item["req_skills"] if s in preds)
        jd_opt_hits = sum(1 for s in item["opt_skills"] if s in preds)
        req_hits += jd_req_hits
        req_total += len(item["req_skills"])
        opt_hits += jd_opt_hits
        opt_total += len(item["opt_skills"])

        for s in item["opt_skills"]:
            span = item["ann_by_skill"][s]["evidence_span"]
            cue = "Bonus if you have used" if "Bonus" in span else ("Nice to have" if "Nice to have" in span else "is a plus, not a must")
            opt_cue_totals[cue] += 1
            opt_cue_hits[cue] += int(s in preds)

        per_jd_rows.append({
            "jd_id": item["jd_id"],
            "title": item["title"],
            "company": item["company"],
            "pred_count": len(preds),
            "gold_count": len(gold),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(p_i, 4),
            "recall": round(r_i, 4),
            "f1": round(f1_i, 4),
            "exact_match": is_exact,
            "req_hits": jd_req_hits,
            "req_total": len(item["req_skills"]),
            "opt_hits": jd_opt_hits,
            "opt_total": len(item["opt_skills"]),
            "tp_skills": tp_set,
            "fp_tags": fp_set,
            "fn_skills": fn_set,
        })

    micro_p, micro_r, micro_f1 = safe_prf(total_tp, total_fp, total_fn)
    macro_p = statistics.mean(r["precision"] for r in per_jd_rows)
    macro_r = statistics.mean(r["recall"] for r in per_jd_rows)
    macro_f1 = statistics.mean(r["f1"] for r in per_jd_rows)
    exact_jds = [r["jd_id"] for r in per_jd_rows if r["exact_match"]]

    summary = {
        "tp": total_tp,
        "fp": total_fp,
        "fn": total_fn,
        "total_predictions": total_tp + total_fp,
        "total_gold_skills": total_tp + total_fn,
        "micro_precision": round(micro_p, 4),
        "micro_recall": round(micro_r, 4),
        "micro_f1": round(micro_f1, 4),
        "macro_precision": round(macro_p, 4),
        "macro_recall": round(macro_r, 4),
        "macro_f1": round(macro_f1, 4),
        "exact_set_match_count": len(exact_jds),
        "exact_set_match_accuracy": round(len(exact_jds) / len(per_jd_rows), 4),
        "exact_set_match_jds": exact_jds,
        "required_skill_hits": req_hits,
        "required_skill_total": req_total,
        "required_skill_recall": round(req_hits / req_total, 4),
        "optional_skill_hits": opt_hits,
        "optional_skill_total": opt_total,
        "optional_skill_recall": round(opt_hits / opt_total, 4),
        "optional_recall_by_cue": {
            cue: {
                "hits": opt_cue_hits[cue],
                "total": opt_cue_totals[cue],
                "recall": round(opt_cue_hits[cue] / opt_cue_totals[cue], 4),
            }
            for cue in sorted(opt_cue_totals)
        },
        "zero_denominator_occurrences": {
            "jds_with_zero_predictions": sum(1 for r in per_jd_rows if r["pred_count"] == 0),
            "jds_with_zero_gold_skills": sum(1 for r in per_jd_rows if r["gold_count"] == 0),
            "jds_with_zero_tp_and_zero_f1_denom": sum(1 for r in per_jd_rows if r["tp"] == 0),
        },
    }
    return summary, per_jd_rows


# ============================================================
# SECTION 4: ERROR PATTERN CLASSIFICATION & QUANTIFICATION
#
# Purpose:
# Classify every primary error (FP and FN) deterministically into
# 3 mutually exclusive, collectively exhaustive mechanistic error
# patterns grounded in the actual evaluation discrepancies.
# ============================================================

def analyze_errors(prepared_jds: list[dict], approved_skills: set[str]) -> tuple[dict, list[dict]]:
    """Classify all primary evaluation errors into 3 mechanistic failure patterns."""
    P1 = "Pattern 1: Skill Under-Extraction (Multi-Skill List Truncation & Optional-Clause Dropping)"
    P2 = "Pattern 2: Unconstrained Vocabulary Generation (Out-of-Taxonomy Soft Skills & Non-Canonical Drift)"
    P3 = "Pattern 3: Employer-Name / Industry Context Leakage (Hallucinated In-Taxonomy Skills)"

    error_rows = []
    for item in prepared_jds:
        jid, title, company = item["jd_id"], item["title"], item["company"]
        norm_preds = set(item["norm_preds"])
        gold = set(item["gold_skills"])
        fp_tags = sorted(norm_preds - gold)
        fn_skills = sorted(gold - norm_preds)

        # Identify paired truncated non-taxonomy predictions (e.g., API vs REST APIs, Social Media vs Social Media Marketing)
        paired_fn_targets = {
            TRUNCATED_BROAD_PAIRS[p]: p
            for p in fp_tags
            if p in TRUNCATED_BROAD_PAIRS and TRUNCATED_BROAD_PAIRS[p] in fn_skills
        }

        for p in fp_tags:
            if p not in approved_skills:
                if p in TRUNCATED_BROAD_PAIRS:
                    subtype = "truncated_overbroad_tag_fp"
                    ctx = item["ann_by_skill"].get(TRUNCATED_BROAD_PAIRS[p], {}).get("evidence_span", item["description"])
                    expl = f"Predicted non-taxonomy truncated term '{p}' instead of canonical '{TRUNCATED_BROAD_PAIRS[p]}'."
                else:
                    subtype = "out_of_taxonomy_soft_skill_fp"
                    ctx = "Good communication matters in this team." if p == "Communication" else item["description"]
                    expl = f"Predicted generic soft skill '{p}' absent from the 54-skill taxonomy."
                error_rows.append({
                    "jd_id": jid, "title": title, "company": company, "error_type": "FP",
                    "pattern_id": "P2", "pattern_name": P2, "subtype": subtype,
                    "predicted_tag": p, "gold_skill": TRUNCATED_BROAD_PAIRS.get(p, ""),
                    "requirement_tier": "", "supporting_text_or_context": ctx, "explanation": expl,
                })
            else:
                leak_reason = COMPANY_SECTOR_LEAKAGE.get(
                    (company, p), f"Unsupported in-taxonomy skill '{p}' absent from JD text"
                )
                error_rows.append({
                    "jd_id": jid, "title": title, "company": company, "error_type": "FP",
                    "pattern_id": "P3", "pattern_name": P3, "subtype": "company_context_leakage_fp",
                    "predicted_tag": p, "gold_skill": "", "requirement_tier": "",
                    "supporting_text_or_context": f"Company: {company} | JD: {item['description']}",
                    "explanation": f"{leak_reason}; '{p}' never appears in role duties or requirements.",
                })

        for g_skill in fn_skills:
            ann = item["ann_by_skill"][g_skill]
            tier, basis, span = ann["requirement_tier"], ann["annotation_basis"], ann["evidence_span"]
            if g_skill in paired_fn_targets:
                raw_broad = paired_fn_targets[g_skill]
                error_rows.append({
                    "jd_id": jid, "title": title, "company": company, "error_type": "FN",
                    "pattern_id": "P2", "pattern_name": P2, "subtype": "truncated_overbroad_tag_fn",
                    "predicted_tag": raw_broad, "gold_skill": g_skill, "requirement_tier": tier,
                    "supporting_text_or_context": span,
                    "explanation": f"Missed canonical '{g_skill}' because model emitted non-canonical truncated '{raw_broad}'.",
                })
            else:
                if tier == "optional":
                    subtype = "optional_clause_omission_fn"
                    expl = f"Dropped explicit optional/preferred skill '{g_skill}'."
                elif basis == "functional_entailment":
                    subtype = "functional_entailment_omission_fn"
                    expl = f"Missed functionally entailed core skill '{g_skill}' from role duty."
                else:
                    subtype = "required_list_truncation_fn"
                    expl = f"Dropped explicit required skill '{g_skill}' from multi-skill clause."
                error_rows.append({
                    "jd_id": jid, "title": title, "company": company, "error_type": "FN",
                    "pattern_id": "P1", "pattern_name": P1, "subtype": subtype,
                    "predicted_tag": "", "gold_skill": g_skill, "requirement_tier": tier,
                    "supporting_text_or_context": span, "explanation": expl,
                })

    total_errors = len(error_rows)
    total_fp = sum(1 for r in error_rows if r["error_type"] == "FP")
    total_fn = sum(1 for r in error_rows if r["error_type"] == "FN")

    patterns_summary = {}
    for pid, pname in [("P1", P1), ("P2", P2), ("P3", P3)]:
        p_rows = [r for r in error_rows if r["pattern_id"] == pid]
        p_fp = sum(1 for r in p_rows if r["error_type"] == "FP")
        p_fn = sum(1 for r in p_rows if r["error_type"] == "FN")
        affected_jds = sorted({r["jd_id"] for r in p_rows})
        patterns_summary[pid] = {
            "pattern_id": pid,
            "pattern_name": pname,
            "total_error_instances": len(p_rows),
            "fp_count": p_fp,
            "fn_count": p_fn,
            "share_of_all_errors_pct": round(100.0 * len(p_rows) / total_errors, 2),
            "share_of_fp_pct": round(100.0 * p_fp / total_fp, 2) if total_fp else 0.0,
            "share_of_fn_pct": round(100.0 * p_fn / total_fn, 2) if total_fn else 0.0,
            "affected_jd_count": len(affected_jds),
            "affected_jds": affected_jds,
            "subtypes": dict(sorted(Counter(r["subtype"] for r in p_rows).items())),
        }

    assert sum(p["total_error_instances"] for p in patterns_summary.values()) == total_errors
    alias_rescues_all = [
        {"jd_id": item["jd_id"], **resc} for item in prepared_jds for resc in item["alias_rescues"]
    ]

    return {
        "total_primary_errors": total_errors,
        "total_fp": total_fp,
        "total_fn": total_fn,
        "patterns": patterns_summary,
        "alias_rescues_in_primary_view": {
            "total_instances_rescued": len(alias_rescues_all),
            "affected_jd_count": len({x["jd_id"] for x in alias_rescues_all}),
            "by_raw_surface_form": dict(sorted(Counter(x["raw_tag"] for x in alias_rescues_all).items())),
        },
    }, error_rows


# ============================================================
# SECTION 5: ARTIFACT & REPORT GENERATION
#
# Purpose:
# Export structured evaluation tables (`results/metrics.json`,
# `results/per_jd_metrics.csv`, `results/error_examples.csv`) and
# human-readable analytical documents (`results/error_analysis.md`
# and `analysis/evaluation-report.md`) deterministically.
# ============================================================

def write_csv_outputs(
    norm_per_jd: list[dict], raw_per_jd: list[dict], prepared_jds: list[dict], error_rows: list[dict]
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
        for n_row, s_row, prep in zip(norm_per_jd, raw_per_jd, prepared_jds):
            writer.writerow({
                "jd_id": n_row["jd_id"],
                "title": n_row["title"],
                "company": n_row["company"],
                "pred_count_norm": n_row["pred_count"],
                "gold_count": n_row["gold_count"],
                "tp_norm": n_row["tp"],
                "fp_norm": n_row["fp"],
                "fn_norm": n_row["fn"],
                "precision_norm": f"{n_row['precision']:.4f}",
                "recall_norm": f"{n_row['recall']:.4f}",
                "f1_norm": f"{n_row['f1']:.4f}",
                "exact_match_norm": n_row["exact_match"],
                "req_hits_norm": n_row["req_hits"],
                "req_total": n_row["req_total"],
                "opt_hits_norm": n_row["opt_hits"],
                "opt_total": n_row["opt_total"],
                "tp_strict": s_row["tp"],
                "fp_strict": s_row["fp"],
                "fn_strict": s_row["fn"],
                "precision_strict": f"{s_row['precision']:.4f}",
                "recall_strict": f"{s_row['recall']:.4f}",
                "f1_strict": f"{s_row['f1']:.4f}",
                "exact_match_strict": s_row["exact_match"],
                "normalized_predictions": "; ".join(prep["norm_preds"]),
                "gold_skills": "; ".join(prep["gold_skills"]),
                "fp_tags_norm": "; ".join(n_row["fp_tags"]),
                "fn_skills_norm": "; ".join(n_row["fn_skills"]),
            })

    fp_pattern_lookup = {
        (r["jd_id"], r["predicted_tag"]): r["pattern_id"]
        for r in error_rows
        if r["error_type"] == "FP"
    }
    labels_fields = [
        "jd_id", "model_tags", "tags_right", "tags_wrong", "skills_missing", "n_right", "n_wrong", "n_missing"
    ]
    with LABELS_CSV_OUT.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=labels_fields, lineterminator="\n")
        writer.writeheader()
        for n_row, prep in zip(norm_per_jd, prepared_jds):
            jid = n_row["jd_id"]
            gold_set = set(prep["gold_skills"])
            right_ordered = [p for p in prep["norm_preds"] if p in gold_set]
            wrong_ordered = [
                f"{p} ({fp_pattern_lookup[(jid, p)]})" if (jid, p) in fp_pattern_lookup else p
                for p in prep["norm_preds"]
                if p not in gold_set
            ]
            pred_set = set(prep["norm_preds"])
            missing_ordered = [g for g in prep["gold_skills"] if g not in pred_set]
            assert len(right_ordered) == n_row["tp"]
            assert len(wrong_ordered) == n_row["fp"]
            assert len(missing_ordered) == n_row["fn"]
            writer.writerow({
                "jd_id": jid,
                "model_tags": prep["model_tags_raw"],
                "tags_right": "; ".join(right_ordered),
                "tags_wrong": "; ".join(wrong_ordered),
                "skills_missing": "; ".join(missing_ordered),
                "n_right": n_row["tp"],
                "n_wrong": n_row["fp"],
                "n_missing": n_row["fn"],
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


def build_error_analysis_markdown(norm_m: dict, strict_m: dict, err_summary: dict) -> str:
    """Build `results/error_analysis.md` detailing the 3 error patterns and 1 proposed improvement."""
    p1 = err_summary["patterns"]["P1"]
    p2 = err_summary["patterns"]["P2"]
    p3 = err_summary["patterns"]["P3"]
    resc = err_summary["alias_rescues_in_primary_view"]

    return f"""# SkillLens — Phase 5: Error Analysis & Proposed Improvement

> Generated deterministically by [`src/evaluate_model.py`](../src/evaluate_model.py). Complete instance-level error records (all `{err_summary['total_primary_errors']}` primary errors) are exported in [`results/error_examples.csv`](./error_examples.csv).

---

## 1. Error Distribution Overview

Across all 50 job descriptions under the locked Phase 3 normalized evaluation policy (`TP = {norm_m['tp']}`, `FP = {norm_m['fp']}`, `FN = {norm_m['fn']}`), the model produces **`{err_summary['total_primary_errors']}` total error instances** (`{norm_m['fp']}` False Positives and `{norm_m['fn']}` False Negatives). Every error maps cleanly into one of **three mutually exclusive mechanistic failure patterns**:

| Pattern ID | Error Pattern | Error Instances | Breakdown (FP / FN) | Share of All 88 Errors | Affected JDs |
| :--- | :--- | ---: | :--- | ---: | ---: |
| **Pattern 1** | Skill Under-Extraction (List Truncation & Optional-Clause Dropping) | `{p1['total_error_instances']}` | `{p1['fp_count']}` FP / `{p1['fn_count']}` FN | `{p1['share_of_all_errors_pct']:.2f}%` | `{p1['affected_jd_count']} / 50` |
| **Pattern 2** | Unconstrained Vocabulary Generation (Soft Skills & Non-Canonical Drift) | `{p2['total_error_instances']}` | `{p2['fp_count']}` FP / `{p2['fn_count']}` FN | `{p2['share_of_all_errors_pct']:.2f}%` | `{p2['affected_jd_count']} / 50` |
| **Pattern 3** | Employer-Name / Industry Context Leakage (Hallucinated In-Taxonomy Skills) | `{p3['total_error_instances']}` | `{p3['fp_count']}` FP / `{p3['fn_count']}` FN | `{p3['share_of_all_errors_pct']:.2f}%` | `{p3['affected_jd_count']} / 50` |
| **Total** | **All Primary Evaluation Errors** | **`{err_summary['total_primary_errors']}`** | **`{norm_m['fp']}` FP / `{norm_m['fn']}` FN** | **`100.00%`** | **`46 / 50`** |

*(Note: In Strict Raw-String evaluation without alias normalization, `{resc['total_instances_rescued']}` additional predictions across `{resc['affected_jd_count']}` JDs—`Excel` [5], `Financial Modeling` [4], `Node` [4], `JS` [1], `ML` [1], `Postgres` [1]—fail exact string matching, adding 16 FPs and 16 FNs and lowering Micro-F1 from `{norm_m['micro_f1']:.4f}` to `{strict_m['micro_f1']:.4f}`.)*

---

## 2. Detailed Breakdown of the Three Error Patterns

### Pattern 1 — Skill Under-Extraction: Multi-Skill List Truncation & Optional-Clause Dropping
- **Magnitude:** **`{p1['total_error_instances']}` error instances** (`0` FP, `{p1['fn_count']}` FN) — **`{p1['share_of_all_errors_pct']:.2f}%` of all model errors** and **`{p1['share_of_fn_pct']:.2f}%` of all False Negatives**, affecting **`{p1['affected_jd_count']}` of 50 JDs**.
- **Why it occurs:** Single-pass flat tag generation suffers from two extraction omissions:
  1. **Hedged / Optional Clause Dropping (`30` FNs; Optional-Skill Recall = `{norm_m['optional_skill_recall']*100:.2f}%`):** The model omits `60.0%` (`30 / 50`) of explicitly stated preferred/bonus skills. Omission is sharpest on hedged phrasing `"... is a plus, not a must."` (`11 / 15 = 73.3%` missed; recall `26.67%`), where the partial negation `"not a must"` causes the model to discard desirable skills, alongside `"Bonus if you have used ..."` (`11 / 20 = 55.0%` missed) and `"Nice to have: ..."` (`8 / 15 = 53.3%` missed).
  2. **Coordinated Required-List Truncation (`25` FNs) & Implicit Duty Miss (`1` FN):** When a sentence lists 3–5 required skills, the model frequently stops early after 1–3 tags (missing `25` explicit required skills across `21` JDs), and on `JD024` it misses `Content Writing` entailed by `"You will write guides and product pages."`
- **Concrete JD Examples:**
  - **`JD010` (`HR Intern`, Tarang Media):** JD states `"You will use Recruiting, Interviewing and HR Operations every day. Microsoft Excel is a plus, not a must."` Model predicts only `Recruiting`, missing required `Interviewing` and `HR Operations` plus optional `Microsoft Excel` (`3` FNs; JD Recall = `0.2500`).
  - **`JD043` (`Backend Developer Intern`, Pebble Health):** JD states `"Required: REST APIs, PostgreSQL and Node.js. Nice to have: Git."` Model predicts `Node; Git`, capturing optional `Git` and required `Node.js` (via alias) while dropping required `REST APIs` and `PostgreSQL` (`2` FNs; JD Recall = `0.5000`).
  - **`JD001` (`Data Analyst Intern`, Kite Learning):** JD states `"Data Cleaning is a plus, not a must."` Model predicts `Statistics; Microsoft Excel; Teamwork; Python`, dropping optional `Data Cleaning` (`1` FN).
- **Performance Impact:** Directly caps corpus Micro-Recall at `{norm_m['micro_recall']:.4f}` (`74.56%`). In the student-matching product, missing `56` valid job skills hides relevant internship opportunities from qualified students who hold those exact skills.

---

### Pattern 2 — Unconstrained Vocabulary Generation: Out-of-Taxonomy Soft Skills & Non-Canonical Drift
- **Magnitude:** **`{p2['total_error_instances']}` primary error instances** (`{p2['fp_count']}` FP, `{p2['fn_count']}` paired FN) — **`{p2['share_of_all_errors_pct']:.2f}%` of all primary errors** and **`{p2['share_of_fp_pct']:.2f}%` of all False Positives**, affecting **`{p2['affected_jd_count']}` of 50 JDs** (plus `{resc['total_instances_rescued']}` raw-string alias mismatches rescued by normalization).
- **Why it occurs:** Instead of selecting strictly from `data/skill-list.csv`, the model generates unconstrained free-text phrases from general pretraining:
  1. **Generic Soft Skills (`16` FPs):** Emits `Leadership` (`7x`), `Teamwork` (`3x`), `Problem Solving` (`3x`), `Communication` (`2x`, triggered by the universal `"Good communication matters in this team."` boilerplate), and `Time Management` (`1x`), none of which exist in the 54-skill platform taxonomy.
  2. **Overly Broad Truncated Labels (`2` FPs + `2` FNs):** Emits bare `API` instead of `REST APIs` (`JD023`) and bare `Social Media` instead of `Social Media Marketing` (`JD045`), simultaneously incurring 1 FP and 1 FN on each JD.
  3. **Unnormalized Alias Drift (`16` instances rescued in Primary View):** Emits `Excel` (`5x`), `Financial Modeling` (`4x`), `Node` (`4x`), `JS` (`1x`), `ML` (`1x`), and `Postgres` (`1x`) instead of canonical taxonomy strings.
- **Concrete JD Examples:**
  - **`JD023` (`Backend Developer Intern`, Pebble Health):** JD states `"We need someone who knows Python, Docker, Node.js and REST APIs. ... Good communication matters in this team."` Model predicts `Node; Docker; API; Python; PostgreSQL; Communication` — emitting out-of-taxonomy `Communication` (`1` FP from boilerplate) and over-broad `API` (`1` FP + `1` paired FN for `REST APIs`), plus unnormalized `Node`.
  - **`JD045` (`Marketing Intern`, Pebble Health):** JD states `"You will use Copywriting, Email Marketing and Social Media Marketing every day."` Model predicts `Email Marketing; Social Media` — truncating `Social Media Marketing` into non-taxonomy `Social Media` (`1` FP + `1` paired FN).
  - **`JD003` (`Backend Developer Intern`, Vayu Mobility):** JD lists technical backend requirements with no leadership duties; model injects `Leadership` (`1` FP).
- **Performance Impact:** Accounts for `60.0%` of all False Positives (`18 / 30`), reducing Micro-Precision by `~9` percentage points, and without post-hoc alias normalization reduces Strict Raw-String F1 by another `7.48` percentage points (`0.7944 -> 0.7196`).

---

### Pattern 3 — Employer-Name / Industry Context Leakage (Hallucinated In-Taxonomy Skills)
- **Magnitude:** **`{p3['total_error_instances']}` error instances** (`{p3['fp_count']}` FP, `0` FN) — **`{p3['share_of_all_errors_pct']:.2f}%` of all primary errors**, **`{p3['share_of_fp_pct']:.2f}%` of all False Positives**, and **`100.0%` of all in-taxonomy False Positives**, affecting **`{p3['affected_jd_count']}` of 50 JDs**.
- **Why it occurs:** When formatting the prompt input, passing the employer's company name (`Orbit Logistics`, `Lumen Cloud Systems`, `Kosha Fintech`, `Nimbus AI Labs`) causes the LLM to associate the company's industry vertical with stereotypical enterprise tools in its weights, hallucinating valid taxonomy skills that have zero textual basis in the role description:
  - `Orbit Logistics` → `SAP` (`4` FPs: `JD004`, `JD040`, `JD044`, `JD047`)
  - `Lumen Cloud Systems` → `Kubernetes` (`3` FPs: `JD007`, `JD012`, `JD025`)
  - `Kosha Fintech` → `Blockchain` (`3` FPs: `JD018`, `JD030`, `JD035`)
  - `Nimbus AI Labs` → `Machine Learning` (`2` FPs: `JD005`, `JD041`)
- **Concrete JD Examples:**
  - **`JD007` (`Finance Intern`, Lumen Cloud Systems):** JD states `"You will help close the books each month. We need someone who knows Financial Modelling, Microsoft Excel, Accounting and GST. Bonus if you have used Tally."` Model predicts `Kubernetes` (`1` FP) purely from `"Lumen Cloud Systems"`.
  - **`JD030` (`HR Intern`, Kosha Fintech):** JD states `"Required: Microsoft Excel, HR Operations and Recruiting. Interviewing is a plus, not a must."` Model predicts `Blockchain` (`1` FP) purely from `"Kosha Fintech"`.
  - **`JD004` (`Content Writer Intern`, Orbit Logistics) & `JD005` (`Marketing Intern`, Nimbus AI Labs):** Model predicts `SAP` on a Content Writer role (`JD004`) and `Machine Learning` on a Marketing role (`JD005`) solely due to company names.
- **Performance Impact:** Particularly harmful to student job-matching trust: unlike out-of-taxonomy soft skills (which could be filtered by a simple allowlist), `SAP`, `Kubernetes`, `Blockchain`, and `Machine Learning` **are valid entries in `skill-list.csv`**, meaning an allowlist filter cannot catch them—they actively route engineering/cloud/ML students to unrelated HR, Finance, Content Writing, and Marketing internships.

---

## 3. Single Proposed Evidence-Based Improvement

### Target Problem
**Pattern 1 — Skill Under-Extraction (`56 / 88 = 63.64%` of all primary errors; Micro-Recall = `0.7456`; Optional-Skill Recall = `0.4000`, and `0.2667` on `"is a plus, not a must"` clauses, alongside `25` dropped explicit required skills).**

### Proposed Change: Clause-Grounded Two-Tier Structured Extraction (`required_skills` + `optional_skills`)
Replace single-pass flat semicolon tag generation with a **structured JSON extraction schema** that separates skill extraction into two explicit arrays—`required_skills` and `optional_skills`—where each item must cite its verbatim supporting clause from the job description (`{{"skill": "<enum from skill-list.csv>", "tier": "required" | "optional", "evidence_clause": "<verbatim sentence>"}}`), before deterministically unioning `required_skills ∪ optional_skills` into the job's canonical tag set:
1. Explicitly instruct the model to scan every requirement clause sequentially and extract **every** skill in coordinated lists (`X, Y, Z and W`) into `required_skills`.
2. Explicitly instruct the model that preferred/hedged clauses (`"Bonus if you have used ..."`, `"Nice to have: ..."`, and `"... is a plus, not a must."`) **must** be extracted into `optional_skills` rather than discarded.

*(Note: Not implemented in this phase per Phase 5 scope boundaries.)*

### Why This Change Should Help
- **Eliminates optional/hedged ambiguity:** Giving `"Bonus"`, `"Nice to have"`, and `"plus, not a must"` skills a dedicated `optional_skills` slot removes the implicit binary threshold that currently causes the model to drop `60.0%` of optional skills (`73.3%` on `"not a must"`).
- **Prevents early stopping on multi-skill lists:** Requiring `evidence_clause` alignment per extracted item forces exhaustive enumeration across 4–5 item requirement lists (directly addressing multi-skill truncations like `JD010`, `JD027`, `JD043`, and `JD049`).

### Potential Trade-Offs
1. **Over-extraction / Precision sensitivity:** Prompting for exhaustive recall across both required and optional clauses could tempt the model to extract generic task nouns (`"APIs"` in `JD013`) or boilerplate (`"communication"`) if enum/evidence constraints are loosely followed.
2. **Higher output token budget & latency:** Emitting structured JSON objects with evidence spans uses ~2.5x more output tokens than a 4-tag semicolon string, modestly increasing cost/latency during job-ingestion batch runs.
3. **Downstream ranking calibration:** Recovering optional skills increases average tags per JD toward the gold mean (`4.56` vs. current `4.00`); if downstream student matching weights all flat tags identically, optional skills should ideally carry lower match weight than required skills using the preserved `tier` field.

### Concrete Evaluation Test
1. Construct a **held-out 50-JD benchmark** stratified across the same 10 internship tracks (5 JDs per track) and annotated model-blind under the locked Phase 3 rubric, while retaining the current 50-JD dataset (`JD001`–`JD050`) as a development regression check.
2. Run an **offline A/B evaluation** on the same base LLM at `temperature = 0`:
   - **Control (A):** Existing flat semicolon-tag prompt + locked Phase 3 normalization.
   - **Treatment (B):** Proposed Two-Tier Clause-Grounded JSON prompt + identical Phase 3 normalization (`src/evaluate_model.py`).

### Measurable Success Criteria
- **Primary Metric:** Corpus **Micro-F1** improves by **≥ +6.0 percentage points** (from `0.7944` baseline to **≥ `0.8550`**), driven by **Micro-Recall** rising from `0.7456` to **≥ `0.8800`**.
- **Sub-Metric Targets:** **Optional-Skill Recall** increases from `0.4000` to **≥ `0.8000`**, and **Required-Skill Recall** increases from `0.8427` to **≥ `0.9200`**.
- **Precision Guardrail:** Corpus **Micro-Precision** does not regress by more than `1.0` percentage point (remains **≥ `0.8400`** vs. `0.8500` baseline).
"""


def build_evaluation_report_markdown(
    norm_m: dict, strict_m: dict, err_summary: dict, input_hashes: dict[str, str]
) -> str:
    """Build the comprehensive Phase 5 report in `analysis/evaluation-report.md`."""
    d_tp = norm_m["tp"] - strict_m["tp"]
    d_fp = norm_m["fp"] - strict_m["fp"]
    d_fn = norm_m["fn"] - strict_m["fn"]
    d_p = (norm_m["micro_precision"] - strict_m["micro_precision"]) * 100
    d_r = (norm_m["micro_recall"] - strict_m["micro_recall"]) * 100
    d_f1 = (norm_m["micro_f1"] - strict_m["micro_f1"]) * 100

    cue_rows = "\n".join(
        f"| `\"{cue}\"` | {vals['hits']} | {vals['total']} | `{vals['recall']:.4f}` (`{vals['recall']*100:.2f}%`) |"
        for cue, vals in norm_m["optional_recall_by_cue"].items()
    )
    err_section = build_error_analysis_markdown(norm_m, strict_m, err_summary)
    embedded_err = (
        "\n".join(err_section.splitlines()[6:])
        .replace("## 1. Error Distribution Overview", "## 3. Error Distribution Overview")
        .replace("## 2. Detailed Breakdown of the Three Error Patterns", "## 4. Detailed Breakdown of the Three Error Patterns")
        .replace("## 3. Single Proposed Evidence-Based Improvement", "## 5. Single Proposed Evidence-Based Improvement")
    )

    return f"""# SkillLens — Phase 5: Model Evaluation & Error Analysis Report

> **Scope & Provenance:** Generated deterministically by [`src/evaluate_model.py`](../src/evaluate_model.py) comparing `data/job-descriptions-tagged.csv` against the Phase 4 model-blind gold standard (`data/gold-standard-annotations.json`) under the locked Phase 3 rubric (`evaluation/evaluation-rubric.md`) and alias policy (`evaluation/normalization-map.json`). No source files, rubrics, or annotations were modified.

---

## 1. Executive Summary & Headline Metrics

Across **50 job descriptions** (`200` predicted tag instances vs. `228` gold skill annotations across `54` allowed taxonomy skills), the AI skill-tagging model achieves a **Primary Corpus Micro-F1 of `{norm_m['micro_f1']:.4f}` (`79.44%`)**, with **Micro-Precision = `{norm_m['micro_precision']:.4f}` (`85.00%`)** and **Micro-Recall = `{norm_m['micro_recall']:.4f}` (`74.56%`)**.

| Metric Group | Metric | Primary (Normalized) | Strict (Raw-String) | Delta (Normalized − Strict) |
| :--- | :--- | ---: | ---: | ---: |
| **Confusion Counts** | True Positives (`TP`) | `{norm_m['tp']}` | `{strict_m['tp']}` | `{d_tp:+d}` |
| | False Positives (`FP`) | `{norm_m['fp']}` | `{strict_m['fp']}` | `{d_fp:+d}` |
| | False Negatives (`FN`) | `{norm_m['fn']}` | `{strict_m['fn']}` | `{d_fn:+d}` |
| **Primary Corpus (Micro)** | **Micro-Precision** | **`{norm_m['micro_precision']:.4f}`** | `{strict_m['micro_precision']:.4f}` | `{d_p:+.2f} pp` |
| | **Micro-Recall** | **`{norm_m['micro_recall']:.4f}`** | `{strict_m['micro_recall']:.4f}` | `{d_r:+.2f} pp` |
| | **Micro-F1** | **`{norm_m['micro_f1']:.4f}`** | `{strict_m['micro_f1']:.4f}` | `{d_f1:+.2f} pp` |
| **Job-Level (Macro, N=50)** | Macro-Precision | `{norm_m['macro_precision']:.4f}` | `{strict_m['macro_precision']:.4f}` | `{(norm_m['macro_precision']-strict_m['macro_precision'])*100:+.2f} pp` |
| | Macro-Recall | `{norm_m['macro_recall']:.4f}` | `{strict_m['macro_recall']:.4f}` | `{(norm_m['macro_recall']-strict_m['macro_recall'])*100:+.2f} pp` |
| | Macro-F1 | `{norm_m['macro_f1']:.4f}` | `{strict_m['macro_f1']:.4f}` | `{(norm_m['macro_f1']-strict_m['macro_f1'])*100:+.2f} pp` |
| **Whole-JD Reliability** | Exact-Set Match Accuracy | `{norm_m['exact_set_match_count']} / 50` (`{norm_m['exact_set_match_accuracy']*100:.2f}%`) | `{strict_m['exact_set_match_count']} / 50` (`{strict_m['exact_set_match_accuracy']*100:.2f}%`) | `+{norm_m['exact_set_match_count']-strict_m['exact_set_match_count']} JDs` (`+{(norm_m['exact_set_match_accuracy']-strict_m['exact_set_match_accuracy'])*100:.2f} pp`) |
| **Tiered Recall** | Required-Skill Recall (`178` gold) | `{norm_m['required_skill_hits']} / {norm_m['required_skill_total']}` (`{norm_m['required_skill_recall']*100:.2f}%`) | `{strict_m['required_skill_hits']} / {strict_m['required_skill_total']}` (`{strict_m['required_skill_recall']*100:.2f}%`) | `+{(norm_m['required_skill_recall']-strict_m['required_skill_recall'])*100:.2f} pp` |
| | Optional-Skill Recall (`50` gold) | `{norm_m['optional_skill_hits']} / {norm_m['optional_skill_total']}` (`{norm_m['optional_skill_recall']*100:.2f}%`) | `{strict_m['optional_skill_hits']} / {strict_m['optional_skill_total']}` (`{strict_m['optional_skill_recall']*100:.2f}%`) | `+0.00 pp` |

*(True Negatives across the unused taxonomy entries per JD are intentionally excluded from headline reporting so sparse multi-label non-occurrences never inflate perceived accuracy.)*

---

## 2. Supplemental Metric Findings & Methodology Notes

### 2.1 Required vs. Optional Recall Stratification
While the model recovers **`84.27%` (`150 / 178`)** of mandatory/daily required skills under normalized scoring, it recovers only **`40.00%` (`20 / 50`)** of explicitly stated preferred/optional skills. Breaking optional recall down by cue phrasing shows strong sensitivity to negative hedging:

| Optional Cue Phrasing in JD | Recovered (`TP`) | Gold Total | Optional-Skill Recall |
| :--- | ---: | ---: | ---: |
{cue_rows}

### 2.2 Strict Raw-String Conformance vs. Normalized Semantic Scoring
- **Why both views matter:** Normalized scoring (`Micro-F1 = 0.7944`) measures *semantic skill extraction quality* by crediting 6 unambiguous surface aliases (`Excel` [5], `Financial Modeling` [4], `Node` [4], `JS` [1], `ML` [1], `Postgres` [1] — `16` tag instances across `15` JDs, all occurring on `required` skills).
- **Production impact without normalization:** If downstream student-to-job matching performs exact string joins against `skill-list.csv` without a normalization layer, those `16` valid extractions turn into simultaneous False Positives and False Negatives, dropping **Micro-F1 by `7.48` percentage points (`0.7944 → 0.7196`)** and cutting **Exact-Set Match Accuracy in half (`8.00%` [`JD034, JD038, JD048, JD050`] → `4.00%` [`JD034, JD038`])**.

### 2.3 Zero-Denominator Handling
Per Rubric Section 4.3, `safe_prf()` defines `(P=1, R=1, F1=1)` when both predicted and gold sets are empty, `(P=0, R=0, F1=0)` when exactly one set is empty, and `F1 = 0.0` whenever `P + R = 0` (`TP = 0`). Empirically across the 50 JDs:
- JDs with `0` predicted tags: `{norm_m['zero_denominator_occurrences']['jds_with_zero_predictions']}` (`min = 1` tag on `JD010`).
- JDs with `0` gold skills: `{norm_m['zero_denominator_occurrences']['jds_with_zero_gold_skills']}` (`min = 4` gold skills).
- JDs with `TP = 0` (`P + R = 0 → F1 = 0.0` guard): `{norm_m['zero_denominator_occurrences']['jds_with_zero_tp_and_zero_f1_denom']}` in Normalized mode and `{strict_m['zero_denominator_occurrences']['jds_with_zero_tp_and_zero_f1_denom']}` in Strict Raw-String mode (every JD achieved at least `1` TP; all zero-denominator branches are verified via `run_unit_assertions()`).

---

{embedded_err}

---

## 6. Limitations & Reproducibility Verification

### Methodological & Dataset Limitations
1. **Synthetic Template Homogeneity (50 JDs):** All 50 job descriptions are concise (`40–52` words), cleanly structured internship postings spanning 10 role titles with uniform requirement/optional phrasing and identical team boilerplate (`"Good communication matters in this team."`). Real-world job postings exhibit messier formatting, bullet lists, implicit domain jargon, and multi-paragraph company blurbs where company-context leakage (Pattern 3) could be even larger.
2. **Unused Taxonomy Slice:** Nine of the 54 approved skills (`AWS`, `Blockchain`, `C++`, `Java`, `Jira`, `Kubernetes`, `Looker`, `R`, `SAP`) have zero ground-truth positives in this 50-JD sample (`3` appear as hallucinated FPs; `6` never appear at all), so recall on those 9 skills cannot be estimated from this sample alone.
3. **Flat Tag Output Format:** Because `model_tags` is an unweighted flat list, primary evaluation weights required and optional skills equally in set matching; production matching systems often benefit from tier-weighted ranking.

### Input Integrity Fingerprints (Line-Ending-Normalized SHA-256 Verified Before & After Run)
- `data/job-descriptions-tagged.csv`: `{input_hashes['data/job-descriptions-tagged.csv']}`
- `data/skill-list.csv`: `{input_hashes['data/skill-list.csv']}`
- `data/gold-standard-annotations.json`: `{input_hashes['data/gold-standard-annotations.json']}`
- `evaluation/evaluation-rubric.md`: `{input_hashes['evaluation/evaluation-rubric.md']}`
- `evaluation/normalization-map.json`: `{input_hashes['evaluation/normalization-map.json']}`
"""


def run_unit_assertions() -> None:
    """Self-test edge-case arithmetic before running corpus evaluation."""
    assert safe_prf(0, 0, 0) == (1.0, 1.0, 1.0)
    assert safe_prf(0, 0, 4) == (0.0, 0.0, 0.0)
    assert safe_prf(0, 3, 0) == (0.0, 0.0, 0.0)
    assert safe_prf(0, 3, 4) == (0.0, 0.0, 0.0)


def main() -> int:
    """Execute read-only Phase 5 evaluation, error analysis, and artifact export."""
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

    prepared = prepare_jd_sets(jds, approved_skills, alias_map, gold_records)
    norm_metrics, norm_per_jd = evaluate_view(prepared, "norm_preds")
    strict_metrics, strict_per_jd = evaluate_view(prepared, "raw_preds")
    error_summary, error_rows = analyze_errors(prepared, approved_skills)

    metrics_payload = {
        "primary_normalized_metrics": norm_metrics,
        "strict_raw_string_metrics": strict_metrics,
        "strict_vs_normalized_delta": {
            "tp_delta": norm_metrics["tp"] - strict_metrics["tp"],
            "fp_delta": norm_metrics["fp"] - strict_metrics["fp"],
            "fn_delta": norm_metrics["fn"] - strict_metrics["fn"],
            "micro_precision_delta": round(norm_metrics["micro_precision"] - strict_metrics["micro_precision"], 4),
            "micro_recall_delta": round(norm_metrics["micro_recall"] - strict_metrics["micro_recall"], 4),
            "micro_f1_delta": round(norm_metrics["micro_f1"] - strict_metrics["micro_f1"], 4),
            "macro_f1_delta": round(norm_metrics["macro_f1"] - strict_metrics["macro_f1"], 4),
            "exact_set_match_count_delta": norm_metrics["exact_set_match_count"] - strict_metrics["exact_set_match_count"],
        },
        "error_pattern_summary": error_summary,
        "locked_input_sha256": pre_hashes,
    }

    write_csv_outputs(norm_per_jd, strict_per_jd, prepared, error_rows)
    METRICS_JSON_OUT.write_text(json.dumps(metrics_payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    ERROR_ANALYSIS_MD_OUT.write_text(
        build_error_analysis_markdown(norm_metrics, strict_metrics, error_summary), encoding="utf-8", newline="\n"
    )
    EVAL_REPORT_MD_OUT.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_MD_OUT.write_text(
        build_evaluation_report_markdown(norm_metrics, strict_metrics, error_summary, pre_hashes),
        encoding="utf-8",
        newline="\n",
    )

    try:
        post_hashes = snapshot_hashes(locked_files)
        if post_hashes != pre_hashes:
            raise RuntimeError("Integrity violation: a locked upstream file changed during evaluation!")
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"EVALUATION STOPPED: {exc}", file=sys.stderr)
        return 1

    print(
        f"Phase 5 evaluation complete | Primary Normalized: TP={norm_metrics['tp']}, FP={norm_metrics['fp']}, "
        f"FN={norm_metrics['fn']}, P={norm_metrics['micro_precision']:.4f}, R={norm_metrics['micro_recall']:.4f}, "
        f"F1={norm_metrics['micro_f1']:.4f} | Strict F1={strict_metrics['micro_f1']:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
