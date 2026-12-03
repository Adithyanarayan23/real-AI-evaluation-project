"""SkillLens Phase 6: Candidate Experiment — Clause-Grounded Two-Tier Extraction.

Implements and evaluates the Phase 5 proposed improvement (`Clause-Grounded
Two-Tier Structured Extraction`) as an isolated offline candidate experiment on
the `JD001`–`JD050` development/regression benchmark without modifying any
baseline, rubric, annotation, or source dataset file.
"""

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from string import Template

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

from src import evaluate_model as base_eval
from src.integrity import update_output_manifest, verify_outputs_against_manifest

TEMPLATES_DIR = REPO_ROOT / "src" / "templates"

EXP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = EXP_DIR / "candidate_config.json"
CANDIDATE_PREDS_OUT = EXP_DIR / "candidate_predictions.json"
CANDIDATE_METRICS_OUT = EXP_DIR / "candidate_metrics.json"
CANDIDATE_TIER_METRICS_OUT = EXP_DIR / "candidate_tier_metrics.json"
CANDIDATE_PER_JD_CSV_OUT = EXP_DIR / "candidate_per_jd_metrics.csv"
COMPARISON_REPORT_MD_OUT = REPO_ROOT / "docs" / "comparison_report.md"

MANIFEST_JSON_PATH = REPO_ROOT / "results" / "manifest.json"
BASELINE_METRICS_PATH = REPO_ROOT / "results" / "metrics.json"
BASELINE_PER_JD_PATH = REPO_ROOT / "results" / "per_jd_metrics.csv"
BASELINE_LABELS_PATH = REPO_ROOT / "results" / "labels.csv"
BASELINE_ERR_MD_PATH = REPO_ROOT / "results" / "error_analysis.md"
BASELINE_ERR_CSV_PATH = REPO_ROOT / "results" / "error_examples.csv"
BASELINE_EVAL_REPORT_PATH = REPO_ROOT / "docs" / "evaluation-report.md"

REQUIRED_BASELINE_MANIFEST_OUTPUTS = [
    "results/metrics.json",
    "results/per_jd_metrics.csv",
    "results/labels.csv",
    "results/error_analysis.md",
    "results/error_examples.csv",
    "docs/evaluation-report.md",
]

# Ambiguous short aliases and single-word tokens that collide with ordinary English words
# or abbreviations in free prose:
# - "You will excel at Python" -> verb "excel" must NOT tag Microsoft Excel.
# - "Join our R&D team" -> "R&D" must NOT tag the R language.
# - Short tokens ("Excel", "R", "ML", "JS", "Node", "Git") match ONLY when:
#   (a) never immediately followed by "&" (blocks "R&D"), AND
#   (b) either capitalized in their canonical/title form as written ("Excel", "R", "ML", "JS", "Node", "Git")
#       OR adjacent to another recognized skill token in a coordinated list (e.g., "python, git, and sql").
AMBIGUOUS_SHORT_CASED_FORMS: dict[str, tuple[str, ...]] = {
    "excel": ("Excel", "EXCEL"),
    "r": ("R",),
    "ml": ("ML",),
    "js": ("JS",),
    "node": ("Node", "NODE"),
    "git": ("Git", "GIT"),
}

COMPOUND_COLLOCATION_ALIASES: tuple[tuple[str, str], ...] = (
    # "postgres sql" is a two-word writing of PostgreSQL; claiming the full span first
    # prevents double-matching both PostgreSQL ("postgres") and standalone SQL ("sql").
    ("postgres sql", "PostgreSQL"),
)


# Section 1: Clause & sub-clause segmentation and regex modality classification.

def compile_word_boundary_phrase(phrase: str) -> re.Pattern:
    """Compile a whole-phrase case-insensitive regex with word boundaries at alphanumeric edges."""
    start_b = r"\b" if phrase and phrase[0].isalnum() else ""
    end_b = r"\b" if phrase and phrase[-1].isalnum() else ""
    return re.compile(rf"{start_b}{phrase}{end_b}", re.IGNORECASE)


def split_into_clauses(description: str) -> list[str]:
    """Split description text on newlines, bullet markers, and sentence boundaries."""
    clauses: list[str] = []
    for raw_line in description.splitlines():
        cleaned_line = re.sub(r"^\s*(?:[-*•]+|\d+[.)])\s*", "", raw_line).strip()
        if not cleaned_line:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", cleaned_line):
            if sentence.strip():
                clauses.append(sentence.strip())
    return clauses


def redact_company_and_title_echo(clause: str, company: str, title: str) -> str:
    """Remove company name and verbatim role-title echo from an opening sentence without template regexes."""
    remainder = clause.strip()
    if company.strip():
        remainder = re.sub(rf"\b{re.escape(company.strip())}\b", " ", remainder, flags=re.IGNORECASE)
    if title.strip():
        remainder = re.sub(rf"\b{re.escape(title.strip())}\b", " ", remainder, flags=re.IGNORECASE)
    return remainder


def strip_dataset_opening_scaffolding(clause: str, company: str, title: str, header_patterns: list[str]) -> str:
    """Strip dataset-specific opening announcement scaffolding ('Join X as...', 'X is hiring/needs...') when enabled."""
    remainder = redact_company_and_title_echo(clause, company, title)
    for pat in header_patterns:
        updated = re.sub(pat, "", remainder, count=1, flags=re.IGNORECASE)
        if updated != remainder:
            remainder = updated
            break
    remainder = re.sub(r"\s+for\s+\d+\s+(?:months?|weeks?)\b.*$", "", remainder, flags=re.IGNORECASE)
    remainder = re.sub(r",\s*(?:remote|hybrid|in\s+[A-Za-z ]+)\.?$", "", remainder, flags=re.IGNORECASE)
    return remainder.strip(" .,-;:")


def split_mixed_modality_subclauses(clause: str, optional_patterns: list[re.Pattern], negation_patterns: list[re.Pattern]) -> list[str]:
    """Split a compound sentence on ';', ',', or 'but' when followed by an optional or negation cue."""
    parts = re.split(r"(?:;\s*|,\s+(?=(?:but\s+)?)|(?:\s+but\s+))", clause)
    if len(parts) <= 1:
        return [clause]

    # Only keep splits where a later segment introduces a distinct optional or negation cue;
    # otherwise preserve coordinated skill lists like "Python, SQL, and Git" intact.
    has_cue_shift = any(
        any(p.search(seg) for p in optional_patterns) or any(p.search(seg) for p in negation_patterns)
        for seg in parts[1:]
    )
    if not has_cue_shift:
        return [clause]

    rebuilt: list[str] = []
    for seg in parts:
        seg = seg.strip()
        if not seg:
            continue
        if rebuilt and not (
            any(p.search(seg) for p in optional_patterns) or any(p.search(seg) for p in negation_patterns)
        ):
            # Keep continuation of prior modality attached unless it carries its own cue
            rebuilt[-1] = f"{rebuilt[-1]}, {seg}"
        else:
            rebuilt.append(seg)
    return rebuilt


def classify_subclause_modality(
    subclause: str,
    full_clause: str,
    rules: dict,
    dataset_rules: dict,
    use_dataset_specific_rules: bool,
    optional_patterns: list[re.Pattern],
    negation_patterns: list[re.Pattern],
) -> str:
    """Classify a clause/subclause using start-anchored metadata rules and whole-phrase cue regexes."""
    stripped_clause = full_clause.strip()
    if use_dataset_specific_rules:
        exact_set = {s.lower() for s in dataset_rules.get("exact_boilerplate_clauses", [])}
        if stripped_clause.lower() in exact_set:
            return "excluded_boilerplate"

    for meta_pat in rules["metadata_clause_start_patterns"]:
        if re.search(meta_pat, stripped_clause, flags=re.IGNORECASE):
            return "excluded_metadata"

    for boiler_pat in rules["soft_skill_boilerplate_start_patterns"]:
        if re.search(boiler_pat, stripped_clause, flags=re.IGNORECASE):
            return "excluded_boilerplate"

    is_optional = any(p.search(subclause) for p in optional_patterns)
    is_negated = any(p.search(subclause) for p in negation_patterns)

    # Phrases like "preferred, not required" or "is a plus, not a must" carry both an optional cue
    # and a negation phrase -> treat as optional; pure hard negation ("No prior experience with Docker needed") -> exclude.
    if is_negated and not is_optional:
        return "excluded_negated"
    return "optional" if is_optional else "required"


# Section 2: Longest-span skill & plural matching with context guards for ambiguous short tokens.

def build_taxonomy_matcher(approved_skills: set[str], alias_map: dict[str, str]) -> list[tuple[str, str, re.Pattern]]:
    """Compile longest-first whole-token regex matchers for canonical skills, aliases, plurals, and collocations."""
    surface_to_canonical: dict[str, str] = {}
    for canonical in approved_skills:
        surface_to_canonical[canonical.lower()] = canonical
        # Simple singular/plural handling for canonical skills ending in 's' (e.g., "REST API" <-> "REST APIs",
        # "Design System" <-> "Design Systems") when the stem is multi-word or >= 6 chars.
        if canonical.endswith("s") and not canonical.endswith("ss") and len(canonical) >= 7:
            singular = canonical[:-1]
            surface_to_canonical.setdefault(singular.lower(), canonical)

    for alias_low, canonical in alias_map.items():
        surface_to_canonical[alias_low.lower()] = canonical

    for collocation, canonical in COMPOUND_COLLOCATION_ALIASES:
        surface_to_canonical[collocation.lower()] = canonical

    entries = sorted(surface_to_canonical.items(), key=lambda pair: (-len(pair[0]), pair[0]))
    compiled: list[tuple[str, str, re.Pattern]] = []
    for surface_low, canonical in entries:
        # Allow optional trailing 's' on multi-character alphabetic skills (e.g., "REST APIs" / "REST API")
        pattern = re.compile(
            rf"(?<![A-Za-z0-9+#]){re.escape(surface_low)}(?![A-Za-z0-9+#]|\.[A-Za-z0-9])",
            re.IGNORECASE,
        )
        compiled.append((surface_low, canonical, pattern))
    return compiled


def passes_ambiguous_token_guard(
    surface_low: str, matched_text: str, text: str, span: tuple[int, int], all_raw_spans: list[tuple[int, int, str]]
) -> bool:
    """Block English verb/abbreviation collisions on short tokens ('excel', 'R&D', 'node', 'git', 'js', 'ml')."""
    if surface_low not in AMBIGUOUS_SHORT_CASED_FORMS:
        return True

    start, end = span
    # Never match when immediately followed by '&' (e.g., "R&D" must not tag R) or '-based'/'/' acronym compounds.
    tail = text[end : end + 3]
    if re.match(r"^\s*&", tail):
        return False

    # Accept if capitalized as a proper skill name/acronym (e.g., "Excel", "R", "ML", "JS", "Node", "Git"),
    # EXCEPT sentence-initial "Excel" followed by a preposition ("Excel at/in...") where capitalization is syntactic.
    if matched_text in AMBIGUOUS_SHORT_CASED_FORMS[surface_low]:
        if surface_low == "excel" and start == 0 and re.match(r"^\s+(?:at|in|with|under)\b", text[end:], re.IGNORECASE):
            return False
        return True

    # If written in lowercase (e.g., "python, node, and git" vs "You will excel at Python"),
    # accept ONLY when adjacent to another skill span in a comma/conjunction list, and never before verb prepositions.
    if surface_low == "excel" and re.match(r"^\s+(?:at|in)\b", text[end:], re.IGNORECASE):
        return False

    for other_start, other_end, _ in all_raw_spans:
        if (other_start, other_end) == span:
            continue
        if other_end <= start:
            between = text[other_end:start]
            if re.fullmatch(r"\s*(?:,|/|\band\b|\bor\b|,\s*and|,\s*or)\s*", between, flags=re.IGNORECASE):
                return True
        elif end <= other_start:
            between = text[end:other_start]
            if re.fullmatch(r"\s*(?:,|/|\band\b|\bor\b|,\s*and|,\s*or)\s*", between, flags=re.IGNORECASE):
                return True
    return False


def scan_text_for_skills(text: str, matcher: list[tuple[str, str, re.Pattern]]) -> list[dict]:
    """Scan a text segment using longest-span-first non-overlapping matching plus short-token context guards."""
    occupied_spans: list[tuple[int, int]] = []
    preliminary: list[tuple[int, int, str, str, str]] = []

    for surface_low, canonical, pattern in matcher:
        for match in pattern.finditer(text):
            span = (match.start(), match.end())
            if any(not (span[1] <= u[0] or span[0] >= u[1]) for u in occupied_spans):
                continue
            # Preliminary check before claiming span so "R&D" or verb "excel" doesn't block anything valid
            if surface_low in AMBIGUOUS_SHORT_CASED_FORMS and re.match(r"^\s*&", text[span[1] : span[1] + 3]):
                continue
            occupied_spans.append(span)
            preliminary.append((span[0], span[1], surface_low, canonical, match.group(0)))

    raw_spans_for_list_check = [(s, e, surf) for s, e, surf, _, _ in preliminary]
    accepted = []
    for start, end, surface_low, canonical, matched_text in sorted(preliminary, key=lambda x: x[0]):
        if not passes_ambiguous_token_guard(surface_low, matched_text, text, (start, end), raw_spans_for_list_check):
            continue
        accepted.append({
            "start": start,
            "skill": canonical,
            "matched_text": matched_text,
        })
    return accepted


def extract_two_tier_raw(
    jd_row: dict,
    matcher: list[tuple[str, str, re.Pattern]],
    config: dict,
    use_dataset_specific_rules: bool = False,
) -> dict:
    """Extract two-tier clause-grounded skill candidates from `title` and `description` (`company` excluded).

    Body clauses always determine the tier (`required` vs. `optional`) in ALL modes whenever a skill
    appears in the body. A skill found ONLY in the role title receives `tier="required"` and
    `basis="title_only"`.
    """
    jid = jd_row["jd_id"]
    title = jd_row.get("title", "").strip()
    company = jd_row.get("company", "").strip()
    description = jd_row["description"]
    rules = config["clause_classification_rules"]
    dataset_rules = config.get("dataset_specific_rules", {})

    active_optional_cues = list(rules["optional_modality_cues"])
    header_patterns: list[str] = []
    if use_dataset_specific_rules:
        active_optional_cues.extend(dataset_rules.get("optional_modality_cues", []))
        header_patterns = list(dataset_rules.get("header_scaffolding_patterns", []))

    optional_patterns = [compile_word_boundary_phrase(p) for p in active_optional_cues]
    negation_patterns = [compile_word_boundary_phrase(p) for p in rules["hard_negation_cues"]]

    title_candidates: list[dict] = []
    if title:
        for hit in scan_text_for_skills(title, matcher):
            title_candidates.append({
                "skill": hit["skill"],
                "tier": "required",
                "basis": "title_only",
                "matched_text": hit["matched_text"],
                "evidence_clause": title,
            })

    body_items: list[dict] = []
    clauses = split_into_clauses(description)
    for idx, clause in enumerate(clauses):
        if idx == 0:
            if header_patterns and any(re.search(p, clause, flags=re.IGNORECASE) for p in header_patterns):
                scannable_clause = strip_dataset_opening_scaffolding(clause, company, title, header_patterns)
            else:
                # General rule: redact employer name and verbatim role-title echo on clause 0 so an opening
                # role announcement does not masquerade as a body requirement when the body later marks X optional.
                scannable_clause = redact_company_and_title_echo(clause, company, title)
                # If no `title` field was supplied, salvage any title-embedded skill before "Intern"/"Developer"
                if not title:
                    role_phrase_match = re.search(
                        r"\b([A-Za-z0-9+#./ ]+?\s+(?:Intern|Internship|Developer|Engineer|Analyst|Designer|Writer))\b",
                        scannable_clause,
                        flags=re.IGNORECASE,
                    )
                    if role_phrase_match:
                        role_phrase = role_phrase_match.group(1)
                        for hit in scan_text_for_skills(role_phrase, matcher):
                            title_candidates.append({
                                "skill": hit["skill"],
                                "tier": "required",
                                "basis": "title_only",
                                "matched_text": hit["matched_text"],
                                "evidence_clause": clause,
                            })
                        scannable_clause = scannable_clause.replace(role_phrase, " ")
        else:
            scannable_clause = redact_company_and_title_echo(clause, company, "")

        if not scannable_clause.strip():
            continue

        subclauses = split_mixed_modality_subclauses(scannable_clause, optional_patterns, negation_patterns)
        for sub in subclauses:
            modality = classify_subclause_modality(
                sub,
                clause,
                rules,
                dataset_rules,
                use_dataset_specific_rules,
                optional_patterns,
                negation_patterns,
            )
            if modality.startswith("excluded_"):
                continue
            for hit in scan_text_for_skills(sub, matcher):
                body_items.append({
                    "skill": hit["skill"],
                    "tier": modality,
                    "basis": "clause",
                    "matched_text": hit["matched_text"],
                    "evidence_clause": clause,
                })

    # Body clauses decide the tier in ALL modes; title candidates survive ONLY when absent from body_items.
    body_skills = {item["skill"] for item in body_items}
    title_only_items = [item for item in title_candidates if item["skill"] not in body_skills]

    return {
        "jd_id": jid,
        "extracted_items": body_items + title_only_items,
    }


# Section 3: Structured output validation & safe handling.

def validate_structured_prediction(
    raw_output: object,
    jd_description: str,
    approved_skills: set[str],
    alias_map: dict[str, str],
    jd_title: str = "",
) -> dict:
    """Validate a candidate extraction payload without silently repairing invalid tags."""
    case_lookup = {s.lower(): s for s in approved_skills}

    if not isinstance(raw_output, dict) or "jd_id" not in raw_output or not isinstance(raw_output.get("extracted_items"), list):
        return {
            "jd_id": raw_output.get("jd_id", "<malformed>") if isinstance(raw_output, dict) else "<malformed>",
            "required_skills": [],
            "optional_skills": [],
            "title_only_skills": [],
            "combined_canonical_skills": [],
            "evidence": [],
            "rejected_items": [{"reason": "malformed_payload_structure", "raw": str(raw_output)[:200]}],
            "validation_status": "MALFORMED_OUTPUT",
        }

    jid = str(raw_output["jd_id"])
    req_skills: list[str] = []
    opt_skills: list[str] = []
    title_only_skills: list[str] = []
    evidence_records: list[dict] = []
    rejected_items: list[dict] = []

    # First pass: validate entries and identify all body-clause canonical skills so body tier always wins
    valid_entries: list[tuple[str, str, str, str, str]] = []
    for entry in raw_output["extracted_items"]:
        if not isinstance(entry, dict) or not {"skill", "tier", "evidence_clause"} <= set(entry.keys()):
            rejected_items.append({"reason": "malformed_item_schema", "item": entry})
            continue

        raw_skill = str(entry["skill"]).strip()
        tier = str(entry["tier"]).strip()
        basis = str(entry.get("basis", "clause")).strip()
        clause = str(entry["evidence_clause"]).strip()
        has_matched_text = "matched_text" in entry
        matched_text = str(entry.get("matched_text", "")).strip()

        if tier not in {"required", "optional"}:
            rejected_items.append({"reason": f"invalid_tier:{tier}", "skill": raw_skill})
            continue

        if basis not in {"clause", "title_only"}:
            rejected_items.append({"reason": f"invalid_basis:{basis}", "skill": raw_skill})
            continue

        grounded_in_desc = bool(clause) and clause in jd_description
        grounded_in_title = basis == "title_only" and bool(clause) and bool(jd_title) and clause in jd_title
        if not (grounded_in_desc or grounded_in_title):
            rejected_items.append({"reason": "ungrounded_or_non_verbatim_clause", "skill": raw_skill, "clause": clause})
            continue

        if has_matched_text and (not matched_text or matched_text.lower() not in clause.lower()):
            rejected_items.append({"reason": "matched_text_not_in_clause", "skill": raw_skill, "matched_text": matched_text})
            continue

        normalized = base_eval.normalize_tag(raw_skill, case_lookup, alias_map)
        if normalized not in approved_skills:
            rejected_items.append({"reason": "unmapped_out_of_taxonomy_skill", "skill": raw_skill})
            continue

        valid_entries.append((normalized, tier, basis, matched_text if has_matched_text else raw_skill, clause))

    body_canonical_skills = {norm for norm, _, basis, _, _ in valid_entries if basis == "clause"}

    for normalized, tier, basis, final_matched_text, clause in valid_entries:
        if basis == "title_only" and normalized in body_canonical_skills:
            # Body clause decides the tier whenever a skill appears in both title and body
            continue

        if basis == "title_only":
            tier = "required"
            if normalized not in title_only_skills:
                title_only_skills.append(normalized)

        if tier == "required":
            if normalized not in req_skills:
                req_skills.append(normalized)
            if normalized in opt_skills:
                opt_skills.remove(normalized)
        else:
            if normalized not in req_skills and normalized not in opt_skills:
                opt_skills.append(normalized)

        evidence_records.append({
            "canonical_skill": normalized,
            "requirement_tier": tier,
            "basis": basis,
            "matched_text": final_matched_text,
            "evidence_clause": clause,
        })

    combined = list(dict.fromkeys(req_skills + opt_skills))
    status = "VALID" if not rejected_items else "VALID_WITH_REJECTED_ITEMS"
    return {
        "jd_id": jid,
        "required_skills": req_skills,
        "optional_skills": opt_skills,
        "title_only_skills": title_only_skills,
        "combined_canonical_skills": combined,
        "evidence": evidence_records,
        "rejected_items": rejected_items,
        "validation_status": status,
    }


def run_validation_self_tests(approved_skills: set[str], alias_map: dict[str, str]) -> None:
    """Verify safe handling of malformed payloads, unmapped tags, matched_text, and non-verbatim clauses."""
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

    bad_match_text = validate_structured_prediction(
        {
            "jd_id": "TEST2",
            "extracted_items": [
                {
                    "skill": "Python",
                    "tier": "required",
                    "matched_text": "NonExistentToken",
                    "evidence_clause": "You will use Python every day.",
                }
            ],
        },
        sample_desc,
        approved_skills,
        alias_map,
    )
    assert bad_match_text["validation_status"] == "VALID_WITH_REJECTED_ITEMS"
    assert bad_match_text["combined_canonical_skills"] == []


# Section 4: Candidate evaluation & baseline comparison.

def evaluate_candidate_mode(
    jds: dict[str, dict],
    gold_records: list[dict],
    approved_skills: set[str],
    alias_map: dict[str, str],
    matcher: list[tuple[str, str, re.Pattern]],
    config: dict,
    use_dataset_specific_rules: bool,
) -> dict:
    """Run extraction, validation, and scoring for one configuration mode (general vs dataset-specific)."""
    validated_predictions: list[dict] = []
    validated_by_id: dict[str, dict] = {}
    for jid in sorted(jds):
        raw_cand = extract_two_tier_raw(jds[jid], matcher, config, use_dataset_specific_rules=use_dataset_specific_rules)
        validated = validate_structured_prediction(
            raw_cand,
            jds[jid]["description"],
            approved_skills,
            alias_map,
            jd_title=jds[jid].get("title", ""),
        )
        validated_predictions.append(validated)
        validated_by_id[jid] = validated

    predictions_by_jd = {jid: val["combined_canonical_skills"] for jid, val in validated_by_id.items()}
    candidate_records = base_eval.prepare_custom_prediction_records(jds, approved_skills, gold_records, predictions_by_jd)
    cand_norm_metrics, cand_norm_per_jd = base_eval.evaluate_view(candidate_records, "norm_preds")
    cand_strict_metrics, _ = base_eval.evaluate_view(candidate_records, "raw_preds")
    cand_err_summary, cand_err_rows = base_eval.analyze_errors(candidate_records, approved_skills)
    criteria_results = evaluate_success_criteria(cand_norm_metrics, config["success_criteria_thresholds"])

    # Diagnostic tier agreement against gold required vs optional annotations
    gold_tier_matches = 0
    gold_tier_mismatches: list[dict] = []
    gold_by_id = {r["jd_id"]: r for r in gold_records}
    for jid, val in validated_by_id.items():
        gold_tiers = {a["canonical_skill"]: a["requirement_tier"] for a in gold_by_id[jid]["skill_annotations"]}
        for s in val["required_skills"]:
            if gold_tiers.get(s) == "required":
                gold_tier_matches += 1
            elif s in gold_tiers:
                gold_tier_mismatches.append({"jd_id": jid, "skill": s, "predicted_tier": "required", "gold_tier": gold_tiers[s]})
        for s in val["optional_skills"]:
            if gold_tiers.get(s) == "optional":
                gold_tier_matches += 1
            elif s in gold_tiers:
                gold_tier_mismatches.append({"jd_id": jid, "skill": s, "predicted_tier": "optional", "gold_tier": gold_tiers[s]})

    return {
        "use_dataset_specific_rules": use_dataset_specific_rules,
        "validated_predictions": validated_predictions,
        "validated_by_id": validated_by_id,
        "norm_metrics": cand_norm_metrics,
        "strict_metrics": cand_strict_metrics,
        "norm_per_jd": cand_norm_per_jd,
        "err_summary": cand_err_summary,
        "err_rows": cand_err_rows,
        "criteria_results": criteria_results,
        "tier_alignment": {
            "exact_tier_matches_among_tp": gold_tier_matches,
            "tier_mismatch_count_among_tp": len(gold_tier_mismatches),
            "title_only_extracted_count": sum(len(v["title_only_skills"]) for v in validated_by_id.values()),
            "tier_mismatches_among_tp": gold_tier_mismatches,
        },
    }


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


# Section 5: Comparison artifacts & report generation.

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
        "cand_exact_match", "cand_required_skills", "cand_optional_skills", "cand_title_only_skills",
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
                "cand_title_only_skills": "; ".join(cand.get("title_only_skills", [])),
                "cand_fp_tags": "; ".join(c_row["fp_tags"]),
                "cand_fn_skills": "; ".join(c_row["fn_skills"]),
                "validation_status": cand["validation_status"],
            })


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

    p1_key = base_eval.PatternId.P1.value
    p2_key = base_eval.PatternId.P2.value
    p3_key = base_eval.PatternId.P3.value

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


def compute_tier_metrics(validated_by_id: dict[str, dict], gold_records: list[dict]) -> dict:
    """Tier-level view: a hit counts only when the predicted tier matches the gold tier."""
    req_total = opt_total = 0
    req_hits_any = opt_hits_any = req_hits_tier = opt_hits_tier = 0
    mismatches: list[dict] = []
    for rec in sorted(gold_records, key=lambda r: r["jd_id"]):
        jid = rec["jd_id"]
        gold_req = {a["canonical_skill"] for a in rec["skill_annotations"] if a["requirement_tier"] == "required"}
        gold_opt = {a["canonical_skill"] for a in rec["skill_annotations"] if a["requirement_tier"] == "optional"} - gold_req
        pred_req = set(validated_by_id[jid]["required_skills"])
        pred_opt = set(validated_by_id[jid]["optional_skills"])
        req_total += len(gold_req)
        opt_total += len(gold_opt)
        req_hits_any += len(gold_req & (pred_req | pred_opt))
        opt_hits_any += len(gold_opt & (pred_req | pred_opt))
        req_hits_tier += len(gold_req & pred_req)
        opt_hits_tier += len(gold_opt & pred_opt)
        for skill in sorted(gold_opt & pred_req):
            mismatches.append({"jd_id": jid, "skill": skill, "gold_tier": "optional", "predicted_tier": "required"})
        for skill in sorted(gold_req & pred_opt):
            mismatches.append({"jd_id": jid, "skill": skill, "gold_tier": "required", "predicted_tier": "optional"})

    def rate(hits: int, total: int) -> float:
        return round(hits / total, 4) if total else 0.0

    return {
        "required_gold_total": req_total,
        "optional_gold_total": opt_total,
        "required_recall_any_tier": rate(req_hits_any, req_total),
        "optional_recall_any_tier": rate(opt_hits_any, opt_total),
        "required_recall_by_tier": rate(req_hits_tier, req_total),
        "required_hits_by_tier": req_hits_tier,
        "optional_recall_by_tier": rate(opt_hits_tier, opt_total),
        "optional_hits_by_tier": opt_hits_tier,
        "tier_mismatch_count": len(mismatches),
        "tier_mismatches": mismatches,
    }


def main() -> int:
    """Run the read-only Phase 6 candidate experiment (both with and without dataset-specific rules)."""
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
        verify_outputs_against_manifest(MANIFEST_JSON_PATH, REPO_ROOT, REQUIRED_BASELINE_MANIFEST_OUTPUTS)
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        jds, approved_skills, alias_map, gold_records = base_eval.load_evaluation_inputs()
        baseline_metrics_payload = json.loads(BASELINE_METRICS_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"EXPERIMENT STOPPED: {exc}", file=sys.stderr)
        return 1

    run_validation_self_tests(approved_skills, alias_map)
    matcher = build_taxonomy_matcher(approved_skills, alias_map)

    # Primary candidate evaluation runs with dataset_specific_rules OFF (general extractor)
    general_run = evaluate_candidate_mode(
        jds, gold_records, approved_skills, alias_map, matcher, config, use_dataset_specific_rules=False
    )
    # Secondary comparison run with dataset_specific_rules ON
    dataset_specific_run = evaluate_candidate_mode(
        jds, gold_records, approved_skills, alias_map, matcher, config, use_dataset_specific_rules=True
    )

    cand_norm_metrics = general_run["norm_metrics"]
    cand_strict_metrics = general_run["strict_metrics"]
    cand_norm_per_jd = general_run["norm_per_jd"]
    cand_err_summary = general_run["err_summary"]
    criteria_results = general_run["criteria_results"]
    validated_predictions = general_run["validated_predictions"]
    validated_by_id = general_run["validated_by_id"]

    with BASELINE_PER_JD_PATH.open("r", encoding="utf-8", newline="") as fh:
        base_f1_map = {r["jd_id"]: float(r["f1_norm"]) for r in csv.DictReader(fh)}
    jds_improved = sum(1 for r in cand_norm_per_jd if r["f1"] > base_f1_map[r["jd_id"]] + 1e-9)
    jds_worsened = sum(1 for r in cand_norm_per_jd if r["f1"] < base_f1_map[r["jd_id"]] - 1e-9)
    jds_unchanged = len(cand_norm_per_jd) - jds_improved - jds_worsened

    baseline_norm_metrics = baseline_metrics_payload["primary_normalized_metrics"]
    metrics_out_payload = {
        "experiment_id": config["experiment_id"],
        "execution_mode": config["execution_mode"],
        "benchmark_scope": config["benchmark_scope"],
        "primary_mode": "general_rules_only (use_dataset_specific_rules=False)",
        "validation_status_counts": dict(sorted(Counter(p["validation_status"] for p in validated_predictions).items())),
        "candidate_normalized_metrics": cand_norm_metrics,
        "candidate_strict_raw_string_metrics": cand_strict_metrics,
        "candidate_tier_alignment": general_run["tier_alignment"],
        "candidate_with_dataset_specific_rules": {
            "normalized_metrics": dataset_specific_run["norm_metrics"],
            "strict_raw_string_metrics": dataset_specific_run["strict_metrics"],
            "tier_alignment": dataset_specific_run["tier_alignment"],
            "error_summary": dataset_specific_run["err_summary"],
        },
        "baseline_vs_candidate_normalized_delta": {
            "tp_delta": cand_norm_metrics["tp"] - baseline_norm_metrics["tp"],
            "fp_delta": cand_norm_metrics["fp"] - baseline_norm_metrics["fp"],
            "fn_delta": cand_norm_metrics["fn"] - baseline_norm_metrics["fn"],
            "micro_precision_delta": round(cand_norm_metrics["micro_precision"] - baseline_norm_metrics["micro_precision"], 4),
            "micro_recall_delta": round(cand_norm_metrics["micro_recall"] - baseline_norm_metrics["micro_recall"], 4),
            "micro_f1_delta": round(cand_norm_metrics["micro_f1"] - baseline_norm_metrics["micro_f1"], 4),
            "macro_f1_delta": round(cand_norm_metrics["macro_f1"] - baseline_norm_metrics["macro_f1"], 4),
            "required_skill_recall_delta": round(cand_norm_metrics["required_skill_recall"] - baseline_norm_metrics["required_skill_recall"], 4),
            "optional_skill_recall_delta": round(cand_norm_metrics["optional_skill_recall"] - baseline_norm_metrics["optional_skill_recall"], 4),
            "exact_set_match_count_delta": cand_norm_metrics["exact_set_match_count"] - baseline_norm_metrics["exact_set_match_count"],
            "jds_improved": jds_improved,
            "jds_unchanged": jds_unchanged,
            "jds_worsened": jds_worsened,
        },
        "success_criteria_evaluation": criteria_results,
        "candidate_error_summary": cand_err_summary,
        "locked_upstream_sha256": pre_hashes,
    }

    tier_metrics_payload = {
        "definition": (
            "Tier-level view: a hit counts only when the predicted tier (required|optional) equals the gold tier. "
            "`*_any_tier` fields reproduce the primary tier-agnostic recall for comparison."
        ),
        "general_rules_off": compute_tier_metrics(validated_by_id, gold_records),
        "dataset_specific_rules_on": compute_tier_metrics(dataset_specific_run["validated_by_id"], gold_records),
    }
    CANDIDATE_TIER_METRICS_OUT.write_text(
        json.dumps(tier_metrics_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    CANDIDATE_PREDS_OUT.write_text(json.dumps(validated_predictions, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    CANDIDATE_METRICS_OUT.write_text(json.dumps(metrics_out_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    write_per_jd_comparison_csv(BASELINE_PER_JD_PATH, cand_norm_per_jd, validated_by_id)
    COMPARISON_REPORT_MD_OUT.write_text(
        render_comparison_report(
            config,
            baseline_metrics_payload,
            general_run,
            dataset_specific_run,
            gold_records,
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
        verify_outputs_against_manifest(MANIFEST_JSON_PATH, REPO_ROOT, REQUIRED_BASELINE_MANIFEST_OUTPUTS)
        update_output_manifest(
            MANIFEST_JSON_PATH,
            REPO_ROOT,
            [CANDIDATE_PREDS_OUT, CANDIDATE_METRICS_OUT, CANDIDATE_PER_JD_CSV_OUT, COMPARISON_REPORT_MD_OUT, CANDIDATE_TIER_METRICS_OUT],
        )
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"EXPERIMENT STOPPED: {exc}", file=sys.stderr)
        return 1

    ds_norm = dataset_specific_run["norm_metrics"]
    all_met = all(v["achieved"] for v in criteria_results.values())
    print(
        f"Phase 6 candidate complete | General (dataset_rules=OFF): TP={cand_norm_metrics['tp']}, "
        f"FP={cand_norm_metrics['fp']}, FN={cand_norm_metrics['fn']}, F1={cand_norm_metrics['micro_f1']:.4f} | "
        f"Dataset-rules=ON: TP={ds_norm['tp']}, FP={ds_norm['fp']}, FN={ds_norm['fn']}, F1={ds_norm['micro_f1']:.4f} | "
        f"(Baseline F1={baseline_norm_metrics['micro_f1']:.4f}) | All 5 criteria met: {all_met}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
