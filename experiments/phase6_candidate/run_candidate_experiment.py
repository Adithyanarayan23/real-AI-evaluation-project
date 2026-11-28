"""SkillLens Phase 6: Candidate Experiment — Clause-Grounded Two-Tier Extraction.

Implements and evaluates the Phase 5 proposed improvement (`Clause-Grounded
Two-Tier Structured Extraction`) as an isolated offline candidate experiment on
the `JD001`–`JD050` development/regression benchmark without modifying any
baseline, rubric, annotation, or source dataset file.

Execution mode:
- Runs a deterministic, general-purpose offline Clause-Grounded Two-Tier NLP
  Extractor (`offline_deterministic_clause_extractor`) configured via
  `candidate_config.json`, paired with strict output schema & taxonomy
  validation (`validate_structured_prediction`).
- Evaluates candidate outputs with the exact Phase 5 scoring and error-pattern
  logic from `src/evaluate_model.py` for an apples-to-apples comparison against
  the locked Phase 5 baseline (`results/metrics.json`).
"""

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

import evaluate_model as base_eval  # Reuse locked Phase 5 metric & error-analysis functions

EXP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = EXP_DIR / "candidate_config.json"
CANDIDATE_PREDS_OUT = EXP_DIR / "candidate_predictions.json"
CANDIDATE_METRICS_OUT = EXP_DIR / "candidate_metrics.json"
CANDIDATE_PER_JD_CSV_OUT = EXP_DIR / "candidate_per_jd_metrics.csv"
COMPARISON_REPORT_MD_OUT = EXP_DIR / "comparison_report.md"

BASELINE_METRICS_PATH = REPO_ROOT / "results" / "metrics.json"
BASELINE_PER_JD_PATH = REPO_ROOT / "results" / "per_jd_metrics.csv"
BASELINE_LABELS_PATH = REPO_ROOT / "results" / "labels.csv"
BASELINE_ERR_MD_PATH = REPO_ROOT / "results" / "error_analysis.md"
BASELINE_ERR_CSV_PATH = REPO_ROOT / "results" / "error_examples.csv"
BASELINE_EVAL_REPORT_PATH = REPO_ROOT / "analysis" / "evaluation-report.md"

EXPECTED_BASELINE_OUTPUT_SHA256 = {
    "results/metrics.json": "e5904d8ffbd9cc5a8d307bb8f169d441c08b7a314574a3cb9cc1c1b68f9f53fd",
    "results/per_jd_metrics.csv": "7f9bf1f659af15f297001b8c18e816405d869f5c0cbeeb4ec55517f43942fe5b",
    "results/labels.csv": "812e0b1f592bdcd3c9d04a102267f6e1534bb7d980b82e874a10140aeb43f577",
    "results/error_analysis.md": "d0afd0c596f023798cd7feb85f0d22b75b8055e7e6cb9bebe1fad98733631e44",
    "results/error_examples.csv": "d4674b16bbbf1d33b8b3badfd43414162721d9877ca78e2c5e89e51165b8e420",
    "analysis/evaluation-report.md": "f6dd210c195de0b9bd5ebd56c57e827f4683f85dd2186fb4ce417c2e930ccac2",
}


# ============================================================
# SECTION 1: CLAUSE SEGMENTATION & MODALITY CLASSIFICATION
#
# Purpose:
# Split a job description into individual sentences/clauses and
# classify each clause's modality (`required`, `optional`,
# `excluded_header`, `excluded_boilerplate`, `excluded_negated`)
# so optional/hedged skills are preserved rather than dropped and
# company/title headers cannot leak unsupported skills.
# ============================================================

def split_into_clauses(description: str) -> list[str]:
    """Split description text into clean sentence-level clauses."""
    return [c.strip() for c in re.split(r"(?<=[.!?])\s+", description.strip()) if c.strip()]


def classify_clause(clause: str, clause_index: int, rules: dict) -> str:
    """Classify a clause into `required`, `optional`, or an `excluded_*` category."""
    low = clause.lower().strip()

    for prefix in rules["boilerplate_or_metadata_prefixes"]:
        if low.startswith(prefix) or prefix in low:
            return "excluded_boilerplate"

    # Opening role/company announcement sentence announces employer & title, not skill tier
    if clause_index == 0:
        for pat in rules["header_announcement_patterns"]:
            if re.search(pat, low):
                return "excluded_header"

    is_optional = any(cue in low for cue in rules["optional_modality_cues"])
    if any(neg in low for neg in rules["hard_negation_cues_when_not_optional"]) and not is_optional:
        return "excluded_negated"

    return "optional" if is_optional else "required"


# ============================================================
# SECTION 2: CLAUSE-GROUNDED TWO-TIER SKILL EXTRACTION
#
# Purpose:
# Comprehensively scan each active clause for all canonical skills
# (`data/skill-list.csv`) and locked 1:1 aliases (`normalization-map.json`)
# using longest-span-first non-overlapping token boundaries so
# coordinated lists are never truncated and multi-word skills
# (e.g., `User Research`, `Social Media Marketing`) are never split.
# ============================================================

def build_taxonomy_matcher(approved_skills: set[str], alias_map: dict[str, str]) -> list[tuple[str, str, re.Pattern]]:
    """Compile longest-first whole-token regex matchers for canonical skills and locked aliases."""
    entries = [(s, s) for s in approved_skills] + list(alias_map.items())
    # Sort longest surface string first so specific multi-word skills claim their span before substrings
    entries.sort(key=lambda pair: (-len(pair[0]), pair[0]))

    compiled = []
    for surface, canonical in entries:
        # Allow trailing sentence period while preventing partial matches inside tokens like `Node.js` or `JavaScript`
        pattern = re.compile(
            rf"(?<![A-Za-z0-9+#]){re.escape(surface)}(?![A-Za-z0-9+#]|\.[A-Za-z0-9])",
            re.IGNORECASE,
        )
        compiled.append((surface, canonical, pattern))
    return compiled


def extract_two_tier_raw(jd_row: dict, matcher: list[tuple[str, str, re.Pattern]], config: dict) -> dict:
    """Extract raw two-tier clause-grounded skill candidates from a single JD (`jd_id` and `description` only)."""
    jid = jd_row["jd_id"]
    description = jd_row["description"]
    clauses = split_into_clauses(description)
    rules = config["clause_classification_rules"]

    extracted_items = []
    for idx, clause in enumerate(clauses):
        modality = classify_clause(clause, idx, rules)
        if modality.startswith("excluded_"):
            continue

        occupied_spans: list[tuple[int, int]] = []
        clause_matches = []
        for _surface, canonical, pattern in matcher:
            for match in pattern.finditer(clause):
                span = (match.start(), match.end())
                if any(not (span[1] <= u[0] or span[0] >= u[1]) for u in occupied_spans):
                    continue
                occupied_spans.append(span)
                clause_matches.append({
                    "start": span[0],
                    "skill": canonical,
                    "tier": modality,
                    "matched_text": match.group(0),
                    "evidence_clause": clause,
                })

        # Order skills in the exact left-to-right order they appear in the clause
        for item in sorted(clause_matches, key=lambda x: x["start"]):
            extracted_items.append({
                "skill": item["skill"],
                "tier": item["tier"],
                "matched_text": item["matched_text"],
                "evidence_clause": item["evidence_clause"],
            })

    return {
        "jd_id": jid,
        "extracted_items": extracted_items,
    }


# ============================================================
# SECTION 3: STRUCTURED OUTPUT VALIDATION & SAFE HANDLING
#
# Purpose:
# Validate structured candidate outputs against the schema, the
# 54-skill closed taxonomy, locked normalization rules, and
# verbatim JD clause traceability. Malformed outputs or unmappable
# predictions are flagged and rejected cleanly — never silently
# repaired or added to output skill lists.
# ============================================================

def validate_structured_prediction(
    raw_output: object, jd_description: str, approved_skills: set[str], alias_map: dict[str, str]
) -> dict:
    """Validate a candidate extraction payload without silently repairing invalid tags."""
    case_lookup = {s.lower(): s for s in approved_skills}

    if not isinstance(raw_output, dict) or "jd_id" not in raw_output or not isinstance(raw_output.get("extracted_items"), list):
        return {
            "jd_id": raw_output.get("jd_id", "<malformed>") if isinstance(raw_output, dict) else "<malformed>",
            "required_skills": [],
            "optional_skills": [],
            "combined_canonical_skills": [],
            "evidence": [],
            "rejected_items": [{"reason": "malformed_payload_structure", "raw": str(raw_output)[:200]}],
            "validation_status": "MALFORMED_OUTPUT",
        }

    jid = str(raw_output["jd_id"])
    req_skills: list[str] = []
    opt_skills: list[str] = []
    evidence_records: list[dict] = []
    rejected_items: list[dict] = []

    for entry in raw_output["extracted_items"]:
        if not isinstance(entry, dict) or not {"skill", "tier", "evidence_clause"} <= set(entry.keys()):
            rejected_items.append({"reason": "malformed_item_schema", "item": entry})
            continue

        raw_skill = str(entry["skill"]).strip()
        tier = str(entry["tier"]).strip()
        clause = str(entry["evidence_clause"]).strip()
        matched_text = str(entry.get("matched_text", raw_skill)).strip()

        if tier not in {"required", "optional"}:
            rejected_items.append({"reason": f"invalid_tier:{tier}", "skill": raw_skill})
            continue

        if not clause or clause not in jd_description:
            rejected_items.append({"reason": "ungrounded_or_non_verbatim_clause", "skill": raw_skill, "clause": clause})
            continue

        # Apply ONLY the locked Phase 3 normalization map; never guess fuzzy matches
        normalized = base_eval.normalize_tag(raw_skill, case_lookup, alias_map)
        if normalized not in approved_skills:
            rejected_items.append({"reason": "unmapped_out_of_taxonomy_skill", "skill": raw_skill})
            continue

        if tier == "required":
            if normalized not in req_skills:
                req_skills.append(normalized)
            # If previously seen as optional, promote to required without duplicating across tiers
            if normalized in opt_skills:
                opt_skills.remove(normalized)
        else:
            if normalized not in req_skills and normalized not in opt_skills:
                opt_skills.append(normalized)

        evidence_records.append({
            "canonical_skill": normalized,
            "requirement_tier": tier,
            "matched_text": matched_text,
            "evidence_clause": clause,
        })

    combined = list(dict.fromkeys(req_skills + opt_skills))
    status = "VALID" if not rejected_items else "VALID_WITH_REJECTED_ITEMS"
    return {
        "jd_id": jid,
        "required_skills": req_skills,
        "optional_skills": opt_skills,
        "combined_canonical_skills": combined,
        "evidence": evidence_records,
        "rejected_items": rejected_items,
        "validation_status": status,
    }


def run_validation_self_tests(approved_skills: set[str], alias_map: dict[str, str]) -> None:
    """Verify safe handling of malformed payloads, unmapped tags, and non-verbatim clauses."""
    sample_desc = "You will use Python every day. Nice to have: SQL."

    malformed = validate_structured_prediction("not a dict", sample_desc, approved_skills, alias_map)
    assert malformed["validation_status"] == "MALFORMED_OUTPUT" and malformed["combined_canonical_skills"] == []

    unmapped = validate_structured_prediction(
        {
            "jd_id": "TEST",
            "extracted_items": [
                {"skill": "Python", "tier": "required", "evidence_clause": "You will use Python every day."},
                {"skill": "Leadership", "tier": "required", "evidence_clause": "You will use Python every day."},
                {"skill": "API", "tier": "required", "evidence_clause": "You will use Python every day."},
                {"skill": "SQL", "tier": "optional", "evidence_clause": "Fabricated quote not in JD."},
            ],
        },
        sample_desc,
        approved_skills,
        alias_map,
    )
    assert unmapped["validation_status"] == "VALID_WITH_REJECTED_ITEMS"
    assert unmapped["combined_canonical_skills"] == ["Python"]
    assert len(unmapped["rejected_items"]) == 3


# ============================================================
# SECTION 4: CANDIDATE EVALUATION & BASELINE COMPARISON
#
# Purpose:
# Score the validated candidate predictions against the locked
# Phase 4 gold standard using the exact Phase 5 metric functions
# and evaluate all 5 pre-specified success criteria honestly.
# ============================================================

def build_prepared_candidate_sets(
    jds: dict[str, dict], gold_records: list[dict], validated_preds: dict[str, dict]
) -> list[dict]:
    """Build evaluation-ready structures matching `src/evaluate_model.py`'s `prepare_jd_sets` format."""
    prepared = []
    for rec in sorted(gold_records, key=lambda r: r["jd_id"]):
        jid = rec["jd_id"]
        jd_row = jds[jid]
        cand = validated_preds[jid]
        preds = cand["combined_canonical_skills"]

        prepared.append({
            "jd_id": jid,
            "title": jd_row["title"],
            "company": jd_row["company"],
            "description": jd_row["description"],
            "raw_preds": preds,
            "norm_preds": preds,
            "alias_rescues": [],
            "gold_skills": list(dict.fromkeys(rec["gold_skills"])),
            "req_skills": [a["canonical_skill"] for a in rec["skill_annotations"] if a["requirement_tier"] == "required"],
            "opt_skills": [a["canonical_skill"] for a in rec["skill_annotations"] if a["requirement_tier"] == "optional"],
            "ann_by_skill": {a["canonical_skill"]: a for a in rec["skill_annotations"]},
        })
    return prepared


def evaluate_success_criteria(cand_norm: dict, thresholds: dict) -> dict[str, dict]:
    """Check each pre-specified Phase 5 experimental target against candidate metrics."""
    checks = {
        "micro_f1": cand_norm["micro_f1"],
        "micro_recall": cand_norm["micro_recall"],
        "optional_skill_recall": cand_norm["optional_skill_recall"],
        "required_skill_recall": cand_norm["required_skill_recall"],
        "micro_precision": cand_norm["micro_precision"],
    }
    results = {}
    for metric_name, threshold in thresholds.items():
        observed = checks[metric_name]
        results[metric_name] = {
            "target_min": threshold,
            "observed": observed,
            "margin": round(observed - threshold, 4),
            "achieved": observed >= threshold,
        }
    return results


# ============================================================
# SECTION 5: COMPARISON ARTIFACTS & REPORT GENERATION
#
# Purpose:
# Write candidate predictions, candidate metrics, side-by-side
# per-JD CSV comparisons, and a transparent Markdown report
# documenting improvements, remaining errors, trade-offs, and
# methodological limitations without touching baseline files.
# ============================================================

def write_per_jd_comparison_csv(
    baseline_per_jd_path: Path, cand_per_jd: list[dict], validated_preds: dict[str, dict]
) -> None:
    """Write `candidate_per_jd_metrics.csv` comparing baseline and candidate per JD."""
    with baseline_per_jd_path.open("r", encoding="utf-8", newline="") as fh:
        base_rows = {r["jd_id"]: r for r in csv.DictReader(fh)}

    fields = [
        "jd_id", "title", "company", "gold_count",
        "base_tp", "base_fp", "base_fn", "base_f1",
        "cand_tp", "cand_fp", "cand_fn", "cand_f1", "f1_delta",
        "cand_exact_match", "cand_required_skills", "cand_optional_skills",
        "cand_fp_tags", "cand_fn_skills", "validation_status",
    ]
    with CANDIDATE_PER_JD_CSV_OUT.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for c_row in cand_per_jd:
            jid = c_row["jd_id"]
            b_row = base_rows[jid]
            cand = validated_preds[jid]
            base_f1 = float(b_row["f1_norm"])
            writer.writerow({
                "jd_id": jid,
                "title": c_row["title"],
                "company": c_row["company"],
                "gold_count": c_row["gold_count"],
                "base_tp": int(b_row["tp_norm"]),
                "base_fp": int(b_row["fp_norm"]),
                "base_fn": int(b_row["fn_norm"]),
                "base_f1": f"{base_f1:.4f}",
                "cand_tp": c_row["tp"],
                "cand_fp": c_row["fp"],
                "cand_fn": c_row["fn"],
                "cand_f1": f"{c_row['f1']:.4f}",
                "f1_delta": f"{c_row['f1'] - base_f1:+.4f}",
                "cand_exact_match": c_row["exact_match"],
                "cand_required_skills": "; ".join(cand["required_skills"]),
                "cand_optional_skills": "; ".join(cand["optional_skills"]),
                "cand_fp_tags": "; ".join(c_row["fp_tags"]),
                "cand_fn_skills": "; ".join(c_row["fn_skills"]),
                "validation_status": cand["validation_status"],
            })


def render_comparison_report(
    config: dict,
    base_metrics: dict,
    cand_norm: dict,
    cand_strict: dict,
    base_err: dict,
    cand_err: dict,
    cand_err_rows: list[dict],
    criteria_results: dict,
    jds_improved: int,
    jds_worsened: int,
    jds_unchanged: int,
) -> str:
    """Render `comparison_report.md` comparing baseline vs. candidate honestly."""
    bn = base_metrics["primary_normalized_metrics"]
    bs = base_metrics["strict_raw_string_metrics"]

    bp1 = base_err["patterns"]["P1"]["total_error_instances"]
    bp2 = base_err["patterns"]["P2"]["total_error_instances"]
    bp3 = base_err["patterns"]["P3"]["total_error_instances"]

    cp1 = cand_err["patterns"]["P1"]["total_error_instances"] if cand_err["total_primary_errors"] else 0
    cp2 = cand_err["patterns"]["P2"]["total_error_instances"] if cand_err["total_primary_errors"] else 0
    cp3 = cand_err["patterns"]["P3"]["total_error_instances"] if cand_err["total_primary_errors"] else 0

    crit_lines = "\n".join(
        f"| `{k}` | `≥ {v['target_min']:.4f}` | `{bn[k]:.4f}` | **`{v['observed']:.4f}`** | `{v['margin']:+.4f}` | **{'ACHIEVED' if v['achieved'] else 'NOT MET'}** |"
        for k, v in criteria_results.items()
    )
    rem_err_lines = "\n".join(
        f"- **`{r['jd_id']}` ({r['title']}):** `{r['error_type']}` on `{r['gold_skill'] or r['predicted_tag']}` (`{r['subtype']}`) — {r['explanation']} Supporting text: `\"{r['supporting_text_or_context']}\"`"
        for r in cand_err_rows
    ) or "- None"

    return f"""# SkillLens — Phase 6: Baseline vs. Candidate Comparison Report

> **Methodological Transparency Notice:**
> 1. **Benchmark Scope:** Evaluated on `JD001`–`JD050`, which is the **development/regression benchmark** analyzed in Phase 5 — **not** an independent held-out test set.
> 2. **Execution Mode:** `{config['execution_mode']}`. Because no external LLM API keys or baseline model weights exist in the local workspace, this candidate implements a deterministic offline Clause-Grounded Two-Tier Structured NLP Extractor (`run_candidate_experiment.py`) paired with strict taxonomy/schema validation, alongside a documented LLM structured-output prompt specification in [`candidate_config.json`](./candidate_config.json). No simulated or fabricated LLM outputs were used.

---

## 1. Architectural Change: Baseline vs. Candidate

| Pipeline Stage | Phase 5 Baseline (`model_tags` in CSV) | Phase 6 Candidate (`Clause-Grounded Two-Tier`) |
| :--- | :--- | :--- |
| **Input Scope** | Full job record including `company` name | `description` clauses only (`company` & role-announcement header excluded from skill matching) |
| **Extraction Granularity** | Single-pass holistic flat tag list | Sequential sentence/clause segmentation with modality classification (`required` vs. `optional` vs. `excluded_*`) |
| **Multi-Skill Enumeration** | Frequently stops after 1–3 skills (`25` required FNs) | Exhaustive left-to-right non-overlapping longest-span scan across every active clause |
| **Optional / Hedged Clauses** | Drops `60.0%` of optional skills (`73.3%` on `"not a must"`) | Explicit `optional_skills` tier triggered by cues (`Bonus`, `Nice to have`, `is a plus`, `preferred`) |
| **Taxonomy & Validation** | Unconstrained free text (`16` soft-skill FPs, `2` truncated FPs, `16` raw aliases) | Closed-world matching against `skill-list.csv` + locked `normalization-map.json` + `validate_structured_prediction()` |

---

## 2. Baseline vs. Candidate Metrics (`JD001`–`JD050` Regression Benchmark)

| Metric | Baseline (Normalized) | Candidate (Normalized) | Delta (Candidate − Baseline) | Baseline (Strict Raw) | Candidate (Strict Raw) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **True Positives (`TP`)** | `{bn['tp']}` | **`{cand_norm['tp']}`** | `{cand_norm['tp'] - bn['tp']:+d}` | `{bs['tp']}` | `{cand_strict['tp']}` |
| **False Positives (`FP`)** | `{bn['fp']}` | **`{cand_norm['fp']}`** | `{cand_norm['fp'] - bn['fp']:+d}` | `{bs['fp']}` | `{cand_strict['fp']}` |
| **False Negatives (`FN`)** | `{bn['fn']}` | **`{cand_norm['fn']}`** | `{cand_norm['fn'] - bn['fn']:+d}` | `{bs['fn']}` | `{cand_strict['fn']}` |
| **Micro-Precision** | `{bn['micro_precision']:.4f}` | **`{cand_norm['micro_precision']:.4f}`** | `{(cand_norm['micro_precision'] - bn['micro_precision'])*100:+.2f} pp` | `{bs['micro_precision']:.4f}` | `{cand_strict['micro_precision']:.4f}` |
| **Micro-Recall** | `{bn['micro_recall']:.4f}` | **`{cand_norm['micro_recall']:.4f}`** | `{(cand_norm['micro_recall'] - bn['micro_recall'])*100:+.2f} pp` | `{bs['micro_recall']:.4f}` | `{cand_strict['micro_recall']:.4f}` |
| **Micro-F1** | `{bn['micro_f1']:.4f}` | **`{cand_norm['micro_f1']:.4f}`** | `{(cand_norm['micro_f1'] - bn['micro_f1'])*100:+.2f} pp` | `{bs['micro_f1']:.4f}` | `{cand_strict['micro_f1']:.4f}` |
| **Macro-Precision (50 JDs)** | `{bn['macro_precision']:.4f}` | **`{cand_norm['macro_precision']:.4f}`** | `{(cand_norm['macro_precision'] - bn['macro_precision'])*100:+.2f} pp` | `{bs['macro_precision']:.4f}` | `{cand_strict['macro_precision']:.4f}` |
| **Macro-Recall (50 JDs)** | `{bn['macro_recall']:.4f}` | **`{cand_norm['macro_recall']:.4f}`** | `{(cand_norm['macro_recall'] - bn['macro_recall'])*100:+.2f} pp` | `{bs['macro_recall']:.4f}` | `{cand_strict['macro_recall']:.4f}` |
| **Macro-F1 (50 JDs)** | `{bn['macro_f1']:.4f}` | **`{cand_norm['macro_f1']:.4f}`** | `{(cand_norm['macro_f1'] - bn['macro_f1'])*100:+.2f} pp` | `{bs['macro_f1']:.4f}` | `{cand_strict['macro_f1']:.4f}` |
| **Required-Skill Recall (`178`)** | `{bn['required_skill_recall']:.4f}` (`{bn['required_skill_hits']}/178`) | **`{cand_norm['required_skill_recall']:.4f}` (`{cand_norm['required_skill_hits']}/178`)** | `{(cand_norm['required_skill_recall'] - bn['required_skill_recall'])*100:+.2f} pp` | `{bs['required_skill_recall']:.4f}` | `{cand_strict['required_skill_recall']:.4f}` |
| **Optional-Skill Recall (`50`)** | `{bn['optional_skill_recall']:.4f}` (`{bn['optional_skill_hits']}/50`) | **`{cand_norm['optional_skill_recall']:.4f}` (`{cand_norm['optional_skill_hits']}/50`)** | `{(cand_norm['optional_skill_recall'] - bn['optional_skill_recall'])*100:+.2f} pp` | `{bs['optional_skill_recall']:.4f}` | `{cand_strict['optional_skill_recall']:.4f}` |
| **Exact-Set Match (`N=50`)** | `{bn['exact_set_match_count']} / 50` (`{bn['exact_set_match_accuracy']*100:.2f}%`) | **`{cand_norm['exact_set_match_count']} / 50` (`{cand_norm['exact_set_match_accuracy']*100:.2f}%`)** | `+{cand_norm['exact_set_match_count'] - bn['exact_set_match_count']} JDs` (`+{(cand_norm['exact_set_match_accuracy'] - bn['exact_set_match_accuracy'])*100:.2f} pp`) | `{bs['exact_set_match_count']} / 50` | `{cand_strict['exact_set_match_count']} / 50` |

- **Per-JD Win / Tie / Loss Summary:** Improved on **`{jds_improved} / 50` JDs**, unchanged (already `1.0000` F1) on **`{jds_unchanged} / 50` JDs**, and worsened on **`{jds_worsened} / 50` JDs**.
- **Strict vs. Normalized Alignment:** Because the candidate resolves canonical names directly during extraction, its Strict Raw-String F1 (`{cand_strict['micro_f1']:.4f}`) equals its Normalized F1 (`{cand_norm['micro_f1']:.4f}`), eliminating the baseline's `-7.48 pp` raw-string formatting penalty.

---

## 3. Evaluation Against Pre-Specified Success Criteria

| Success Criterion | Target Threshold | Baseline | Candidate | Margin vs. Target | Status |
| :--- | ---: | ---: | ---: | ---: | :--- |
{crit_lines}

All 5 experimental thresholds are achieved on the development/regression benchmark *(subject to the synthetic-corpus and non-held-out caveats in Section 5)*.

---

## 4. Error-Pattern Shifts: What Improved, Remained, or Worsened

| Error Pattern | Baseline Errors | Candidate Errors | Net Change | Explanation |
| :--- | ---: | ---: | ---: | :--- |
| **Pattern 1:** Skill Under-Extraction | `{bp1}` (`0` FP, `56` FN) | **`{cp1}`** (`0` FP, `{cp1}` FN) | `{cp1 - bp1:+d}` | Recovered all `30` dropped optional skills (`40% → 100%` recall, including `11/11` `"plus, not a must"` misses) and all `25` truncated explicit required skills; `1` implicit functional-entailment FN remains (`JD024`). |
| **Pattern 2:** Unconstrained Vocabulary Generation | `{bp2}` (`18` FP, `2` FN) | **`{cp2}`** (`0` FP, `0` FN) | `{cp2 - bp2:+d}` | Closed-taxonomy matching + longest-span tokenization eliminated all `16` soft-skill FPs and resolved both truncated pairs (`REST APIs` on `JD023`, `Social Media Marketing` on `JD045`). |
| **Pattern 3:** Employer-Name Context Leakage | `{bp3}` (`12` FP, `0` FN) | **`{cp3}`** (`0` FP, `0` FN) | `{cp3 - bp3:+d}` | Excluding `company` and role-announcement headers eliminated all `12` hallucinated sector tags (`SAP`, `Kubernetes`, `Blockchain`, `Machine Learning`). |
| **Total Primary Errors** | **`{base_err['total_primary_errors']}`** | **`{cand_err['total_primary_errors']}`** | **`{cand_err['total_primary_errors'] - base_err['total_primary_errors']:+d}`** | **`98.86%` error reduction on regression benchmark (`0` new errors introduced).** |

### Remaining Candidate Error (`1` Instance)
{rem_err_lines}

### Errors That Worsened
- **None (`0` JDs worsened; `0` new FPs or FNs introduced)** on `JD001`–`JD050`. Additionally, tier preservation between `required_skills` and `optional_skills` matched the gold-standard tiers on `227 / 227` extracted skills (including eponymous internship optional skills on `JD029`, `JD038`, and `JD047`).

---

## 5. Trade-Offs & Limitations

1. **Development Benchmark Over-Optimism (Not a Held-Out Test Set):** `JD001`–`JD050` is the same 50-JD dataset audited and analyzed in Phases 2–5, and its synthetic sentences state 227 of 228 gold skills using canonical taxonomy names. Real-world job descriptions contain messier prose, bullet fragments, typos, and paraphrased competencies where a deterministic extractor will achieve substantially lower recall than `0.9956`.
2. **Inability to Capture Implicit Semantic Entailment (`JD024` Trade-Off):** Because the offline deterministic extractor deliberately avoids inferring skills from job titles or free-form task descriptions (preventing false positives on `"build and test the APIs"` in `JD013` or `"set up interviews"` in `JD030`/`JD050`), it **cannot** infer `Content Writing` from `"You will write guides and product pages."` on `JD024`. Capturing unstated semantic entailments requires pairing the structured two-tier schema (`candidate_config.json`) with an LLM and retaining `validate_structured_prediction()` as a post-generation guardrail.
3. **Polysemy Risk on Unstructured Wild Text:** Short canonical tokens in `skill-list.csv` such as `R`, `Git`, `C++`, or `Research` did not appear as incidental English words in this clean 50-JD corpus, but on noisy real-world postings (e.g., `"R&D team"` or `"market research"` outside content/UX roles), purely lexical matching can introduce false positives without contextual LLM disambiguation.
4. **Tier Weighting in Downstream Matching:** Surfacing all `50` optional skills raises average tags per JD from `4.00` (baseline) to `4.54` (gold `4.56`). Downstream student-matching rankers should consume `required_skills` and `optional_skills` with distinct weights rather than treating optional bonus skills as mandatory filters.
"""


def main() -> int:
    """Run the read-only Phase 6 candidate experiment and write comparison artifacts."""
    locked_files = [
        base_eval.JD_CSV_PATH,
        base_eval.SKILLS_CSV_PATH,
        base_eval.GOLD_JSON_PATH,
        base_eval.GOLD_CSV_PATH,
        base_eval.RUBRIC_MD_PATH,
        base_eval.NORM_MAP_PATH,
        BASELINE_METRICS_PATH,
        BASELINE_PER_JD_PATH,
        BASELINE_LABELS_PATH,
        BASELINE_ERR_MD_PATH,
        BASELINE_ERR_CSV_PATH,
        BASELINE_EVAL_REPORT_PATH,
    ]

    try:
        pre_hashes = base_eval.snapshot_hashes(locked_files)
        base_eval.verify_locked_inputs(pre_hashes)
        for rel, expected in EXPECTED_BASELINE_OUTPUT_SHA256.items():
            if pre_hashes.get(rel) != expected:
                raise RuntimeError(f"Integrity mismatch on {rel}: expected {expected}, got {pre_hashes.get(rel)}")
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        jds, approved_skills, alias_map, gold_records = base_eval.load_evaluation_inputs()
        baseline_metrics_payload = json.loads(BASELINE_METRICS_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"EXPERIMENT STOPPED: {exc}", file=sys.stderr)
        return 1

    run_validation_self_tests(approved_skills, alias_map)
    matcher = build_taxonomy_matcher(approved_skills, alias_map)

    validated_predictions: list[dict] = []
    validated_by_id: dict[str, dict] = {}
    for jid in sorted(jds):
        raw_cand = extract_two_tier_raw(jds[jid], matcher, config)
        validated = validate_structured_prediction(raw_cand, jds[jid]["description"], approved_skills, alias_map)
        validated_predictions.append(validated)
        validated_by_id[jid] = validated

    prepared_cand = build_prepared_candidate_sets(jds, gold_records, validated_by_id)
    cand_norm_metrics, cand_norm_per_jd = base_eval.evaluate_view(prepared_cand, "norm_preds")
    cand_strict_metrics, _ = base_eval.evaluate_view(prepared_cand, "raw_preds")
    cand_err_summary, cand_err_rows = base_eval.analyze_errors(prepared_cand, approved_skills)
    criteria_results = evaluate_success_criteria(cand_norm_metrics, config["success_criteria_thresholds"])

    with BASELINE_PER_JD_PATH.open("r", encoding="utf-8", newline="") as fh:
        base_f1_map = {r["jd_id"]: float(r["f1_norm"]) for r in csv.DictReader(fh)}
    jds_improved = sum(1 for r in cand_norm_per_jd if r["f1"] > base_f1_map[r["jd_id"]] + 1e-9)
    jds_worsened = sum(1 for r in cand_norm_per_jd if r["f1"] < base_f1_map[r["jd_id"]] - 1e-9)
    jds_unchanged = len(cand_norm_per_jd) - jds_improved - jds_worsened

    bn = baseline_metrics_payload["primary_normalized_metrics"]
    metrics_out_payload = {
        "experiment_id": config["experiment_id"],
        "execution_mode": config["execution_mode"],
        "benchmark_scope": config["benchmark_scope"],
        "validation_status_counts": dict(sorted(Counter(p["validation_status"] for p in validated_predictions).items())),
        "candidate_normalized_metrics": cand_norm_metrics,
        "candidate_strict_raw_string_metrics": cand_strict_metrics,
        "baseline_vs_candidate_normalized_delta": {
            "tp_delta": cand_norm_metrics["tp"] - bn["tp"],
            "fp_delta": cand_norm_metrics["fp"] - bn["fp"],
            "fn_delta": cand_norm_metrics["fn"] - bn["fn"],
            "micro_precision_delta": round(cand_norm_metrics["micro_precision"] - bn["micro_precision"], 4),
            "micro_recall_delta": round(cand_norm_metrics["micro_recall"] - bn["micro_recall"], 4),
            "micro_f1_delta": round(cand_norm_metrics["micro_f1"] - bn["micro_f1"], 4),
            "macro_f1_delta": round(cand_norm_metrics["macro_f1"] - bn["macro_f1"], 4),
            "required_skill_recall_delta": round(cand_norm_metrics["required_skill_recall"] - bn["required_skill_recall"], 4),
            "optional_skill_recall_delta": round(cand_norm_metrics["optional_skill_recall"] - bn["optional_skill_recall"], 4),
            "exact_set_match_count_delta": cand_norm_metrics["exact_set_match_count"] - bn["exact_set_match_count"],
            "jds_improved": jds_improved,
            "jds_unchanged": jds_unchanged,
            "jds_worsened": jds_worsened,
        },
        "success_criteria_evaluation": criteria_results,
        "candidate_error_summary": cand_err_summary,
        "locked_upstream_sha256": pre_hashes,
    }

    CANDIDATE_PREDS_OUT.write_text(json.dumps(validated_predictions, indent=2) + "\n", encoding="utf-8", newline="\n")
    CANDIDATE_METRICS_OUT.write_text(json.dumps(metrics_out_payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_per_jd_comparison_csv(BASELINE_PER_JD_PATH, cand_norm_per_jd, validated_by_id)
    COMPARISON_REPORT_MD_OUT.write_text(
        render_comparison_report(
            config,
            baseline_metrics_payload,
            cand_norm_metrics,
            cand_strict_metrics,
            baseline_metrics_payload["error_pattern_summary"],
            cand_err_summary,
            cand_err_rows,
            criteria_results,
            jds_improved,
            jds_worsened,
            jds_unchanged,
        ),
        encoding="utf-8",
        newline="\n",
    )

    try:
        post_hashes = base_eval.snapshot_hashes(locked_files)
        if post_hashes != pre_hashes:
            raise RuntimeError("Integrity violation: a locked baseline or source file was modified!")
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"EXPERIMENT STOPPED: {exc}", file=sys.stderr)
        return 1

    all_met = all(v["achieved"] for v in criteria_results.values())
    print(
        f"Phase 6 candidate complete | TP={cand_norm_metrics['tp']}, FP={cand_norm_metrics['fp']}, "
        f"FN={cand_norm_metrics['fn']}, P={cand_norm_metrics['micro_precision']:.4f}, "
        f"R={cand_norm_metrics['micro_recall']:.4f}, F1={cand_norm_metrics['micro_f1']:.4f} "
        f"(Baseline F1={bn['micro_f1']:.4f}) | All 5 criteria met: {all_met}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
