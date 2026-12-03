"""Markdown report builders for SkillLens baseline and candidate evaluations.

Contains only string-template formatting logic moved verbatim from
`src/evaluate_model.py` and `experiments/phase6_candidate/run_candidate_experiment.py`
so metric computation and Markdown rendering live in separate modules.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from string import Template
from typing import TYPE_CHECKING

try:
    from src.evaluate_model import ErrorSubtype, PatternId
except ModuleNotFoundError:
    from evaluate_model import ErrorSubtype, PatternId

if TYPE_CHECKING:
    from src.evaluate_model import JDRecord

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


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


def render_comparison_report(
    config: dict,
    base_metrics: dict,
    general_run: dict,
    dataset_specific_run: dict,
    gold_records: list[dict],
    jds_improved: int,
    jds_worsened: int,
    jds_unchanged: int,
) -> str:
    """Render `comparison_report.md` from `src/templates/comparison_report.md.tpl`."""
    baseline_norm_metrics = base_metrics["primary_normalized_metrics"]
    baseline_strict_metrics = base_metrics["strict_raw_string_metrics"]
    baseline_error_summary = base_metrics["error_pattern_summary"]

    cand_norm_metrics = general_run["norm_metrics"]
    cand_strict_metrics = general_run["strict_metrics"]
    cand_error_summary = general_run["err_summary"]
    cand_err_rows = general_run["err_rows"]
    criteria_results = general_run["criteria_results"]
    ds_norm_metrics = dataset_specific_run["norm_metrics"]

    n_jds = len(gold_records)
    explicit_gold_count = sum(
        1 for rec in gold_records for a in rec["skill_annotations"] if a["annotation_basis"] == "explicit"
    )

    p1_key = PatternId.P1.value
    p2_key = PatternId.P2.value
    p3_key = PatternId.P3.value

    baseline_p1_errors = baseline_error_summary["patterns"][p1_key]["total_error_instances"]
    baseline_p2_errors = baseline_error_summary["patterns"][p2_key]["total_error_instances"]
    baseline_p3_errors = baseline_error_summary["patterns"][p3_key]["total_error_instances"]

    candidate_p1_errors = cand_error_summary["patterns"][p1_key]["total_error_instances"]
    candidate_p2_errors = cand_error_summary["patterns"][p2_key]["total_error_instances"]
    candidate_p3_errors = cand_error_summary["patterns"][p3_key]["total_error_instances"]

    gen_tier_mis = len(general_run["tier_alignment"]["tier_mismatches_among_tp"])
    ds_tier_mis = len(dataset_specific_run["tier_alignment"]["tier_mismatches_among_tp"])

    comparison_metrics_table = "\n".join([
        "| Metric | Baseline (Normalized) | Baseline (Strict Raw) | Candidate — General Rules (`OFF`) | Candidate — Dataset Rules (`ON`) | Delta (General − Baseline Norm) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
        f"| **True Positives (`TP`)** | `{baseline_norm_metrics['tp']}` | `{baseline_strict_metrics['tp']}` | **`{cand_norm_metrics['tp']}`** | `{ds_norm_metrics['tp']}` | `{cand_norm_metrics['tp'] - baseline_norm_metrics['tp']:+d}` |",
        f"| **False Positives (`FP`)** | `{baseline_norm_metrics['fp']}` | `{baseline_strict_metrics['fp']}` | **`{cand_norm_metrics['fp']}`** | `{ds_norm_metrics['fp']}` | `{cand_norm_metrics['fp'] - baseline_norm_metrics['fp']:+d}` |",
        f"| **False Negatives (`FN`)** | `{baseline_norm_metrics['fn']}` | `{baseline_strict_metrics['fn']}` | **`{cand_norm_metrics['fn']}`** | `{ds_norm_metrics['fn']}` | `{cand_norm_metrics['fn'] - baseline_norm_metrics['fn']:+d}` |",
        f"| **Micro-Precision** | `{baseline_norm_metrics['micro_precision']:.4f}` | `{baseline_strict_metrics['micro_precision']:.4f}` | **`{cand_norm_metrics['micro_precision']:.4f}`** | `{ds_norm_metrics['micro_precision']:.4f}` | `{(cand_norm_metrics['micro_precision'] - baseline_norm_metrics['micro_precision'])*100:+.2f} pp` |",
        f"| **Micro-Recall** | `{baseline_norm_metrics['micro_recall']:.4f}` | `{baseline_strict_metrics['micro_recall']:.4f}` | **`{cand_norm_metrics['micro_recall']:.4f}`** | `{ds_norm_metrics['micro_recall']:.4f}` | `{(cand_norm_metrics['micro_recall'] - baseline_norm_metrics['micro_recall'])*100:+.2f} pp` |",
        f"| **Micro-F1** | `{baseline_norm_metrics['micro_f1']:.4f}` | `{baseline_strict_metrics['micro_f1']:.4f}` | **`{cand_norm_metrics['micro_f1']:.4f}`** | `{ds_norm_metrics['micro_f1']:.4f}` | `{(cand_norm_metrics['micro_f1'] - baseline_norm_metrics['micro_f1'])*100:+.2f} pp` |",
        f"| **Macro-F1 ({n_jds} JDs)** | `{baseline_norm_metrics['macro_f1']:.4f}` | `{baseline_strict_metrics['macro_f1']:.4f}` | **`{cand_norm_metrics['macro_f1']:.4f}`** | `{ds_norm_metrics['macro_f1']:.4f}` | `{(cand_norm_metrics['macro_f1'] - baseline_norm_metrics['macro_f1'])*100:+.2f} pp` |",
        f"| **Required-Skill Recall** | `{baseline_norm_metrics['required_skill_recall']:.4f}` (`{baseline_norm_metrics['required_skill_hits']}/{baseline_norm_metrics['required_skill_total']}`) | `{baseline_strict_metrics['required_skill_recall']:.4f}` | **`{cand_norm_metrics['required_skill_recall']:.4f}` (`{cand_norm_metrics['required_skill_hits']}/{cand_norm_metrics['required_skill_total']}`)** | `{ds_norm_metrics['required_skill_recall']:.4f}` (`{ds_norm_metrics['required_skill_hits']}/{ds_norm_metrics['required_skill_total']}`) | `{(cand_norm_metrics['required_skill_recall'] - baseline_norm_metrics['required_skill_recall'])*100:+.2f} pp` |",
        f"| **Optional-Skill Recall** | `{baseline_norm_metrics['optional_skill_recall']:.4f}` (`{baseline_norm_metrics['optional_skill_hits']}/{baseline_norm_metrics['optional_skill_total']}`) | `{baseline_strict_metrics['optional_skill_recall']:.4f}` | **`{cand_norm_metrics['optional_skill_recall']:.4f}` (`{cand_norm_metrics['optional_skill_hits']}/{cand_norm_metrics['optional_skill_total']}`)** | `{ds_norm_metrics['optional_skill_recall']:.4f}` (`{ds_norm_metrics['optional_skill_hits']}/{ds_norm_metrics['optional_skill_total']}`) | `{(cand_norm_metrics['optional_skill_recall'] - baseline_norm_metrics['optional_skill_recall'])*100:+.2f} pp` |",
        f"| **Exact-Set Match (`N={n_jds}`)** | `{baseline_norm_metrics['exact_set_match_count']} / {n_jds}` (`{baseline_norm_metrics['exact_set_match_accuracy']*100:.2f}%`) | `{baseline_strict_metrics['exact_set_match_count']} / {n_jds}` | **`{cand_norm_metrics['exact_set_match_count']} / {n_jds}` (`{cand_norm_metrics['exact_set_match_accuracy']*100:.2f}%`)** | `{ds_norm_metrics['exact_set_match_count']} / {n_jds}` (`{ds_norm_metrics['exact_set_match_accuracy']*100:.2f}%`) | `+{cand_norm_metrics['exact_set_match_count'] - baseline_norm_metrics['exact_set_match_count']} JDs` |",
        f"| **Tier Mismatches Among TPs** | — | — | `{gen_tier_mis}` | `{ds_tier_mis}` | — |",
    ])

    crit_lines = "\n".join(
        f"| `{k}` | `≥ {v['target_min']:.4f}` | `{baseline_norm_metrics[k]:.4f}` | **`{v['observed']:.4f}`** | `{v['margin']:+.4f}` | **{'ACHIEVED' if v['achieved'] else 'NOT MET'}** |"
        for k, v in criteria_results.items()
    )
    rem_err_lines = "\n".join(
        f"- **`{r['jd_id']}` ({r['title']}):** `{r['error_type']}` on `{r['gold_skill'] or r['predicted_tag']}` (`{r['subtype']}`) — {r['explanation']} Supporting text: `\"{r['supporting_text_or_context']}\"`"
        for r in cand_err_rows
    ) or "- None"

    tpl = Template((TEMPLATES_DIR / "comparison_report.md.tpl").read_text(encoding="utf-8"))
    return tpl.substitute(
        n_jds=n_jds,
        execution_mode=config["execution_mode"],
        comparison_metrics_table=comparison_metrics_table,
        jds_improved=jds_improved,
        jds_unchanged=jds_unchanged,
        jds_worsened=jds_worsened,
        cand_strict_f1=f"{cand_strict_metrics['micro_f1']:.4f}",
        cand_tp=cand_norm_metrics["tp"],
        cand_fp=cand_norm_metrics["fp"],
        cand_fn=cand_norm_metrics["fn"],
        cand_f1=f"{cand_norm_metrics['micro_f1']:.4f}",
        ds_tp=ds_norm_metrics["tp"],
        ds_fp=ds_norm_metrics["fp"],
        ds_fn=ds_norm_metrics["fn"],
        ds_f1=f"{ds_norm_metrics['micro_f1']:.4f}",
        gen_tier_mismatches=gen_tier_mis,
        ds_tier_mismatches=ds_tier_mis,
        criteria_rows=crit_lines,
        base_p1=baseline_p1_errors,
        cand_p1=candidate_p1_errors,
        delta_p1=f"{candidate_p1_errors - baseline_p1_errors:+d}",
        base_p2=baseline_p2_errors,
        cand_p2=candidate_p2_errors,
        delta_p2=f"{candidate_p2_errors - baseline_p2_errors:+d}",
        base_p3=baseline_p3_errors,
        cand_p3=candidate_p3_errors,
        delta_p3=f"{candidate_p3_errors - baseline_p3_errors:+d}",
        base_total_err=baseline_error_summary["total_primary_errors"],
        cand_total_err=cand_error_summary["total_primary_errors"],
        delta_total_err=f"{cand_error_summary['total_primary_errors'] - baseline_error_summary['total_primary_errors']:+d}",
        rem_err_count=len(cand_err_rows),
        rem_err_lines=rem_err_lines,
        explicit_gold_count=explicit_gold_count,
        total_gold=cand_norm_metrics["total_gold_skills"],
    )
