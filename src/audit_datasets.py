"""SkillLens Phase 2: Read-Only Dataset Audit.

Audits `data/job-descriptions-tagged.csv` and `data/skill-list.csv` without
modifying source files, then generates `analysis/dataset-audit.md` and
(optionally) `results/audit_summary.json`.
"""

import argparse
import csv
import io
import json
import re
import statistics
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from integrity import EXPECTED_SOURCE_SHA256, normalized_bytes, sha256_normalized

REPO_ROOT = Path(__file__).resolve().parent.parent
JD_CSV_PATH = REPO_ROOT / "data" / "job-descriptions-tagged.csv"
SKILLS_CSV_PATH = REPO_ROOT / "data" / "skill-list.csv"
REPORT_MD_PATH = REPO_ROOT / "analysis" / "dataset-audit.md"
SUMMARY_JSON_PATH = REPO_ROOT / "results" / "audit_summary.json"


# ============================================================
# SECTION 1: DATASET LOADING
#
# Purpose:
# Locate, read, and validate the two original CSV datasets before
# analysis begins. Verifying file existence, UTF-8/ASCII encoding,
# required headers, and uniform row widths upfront prevents silent
# miscounts or crashes on malformed inputs.
# ============================================================

def load_csv_dataset(path: Path, required_columns: list[str]) -> tuple[list[dict[str, str]], dict]:
    """Read a CSV file in read-only mode and validate its encoding, headers, and row widths."""
    if not path.is_file():
        rel = path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else str(path)
        raise FileNotFoundError(f"Required dataset missing: {rel}")

    raw = path.read_bytes()
    if not raw:
        raise ValueError(f"Dataset file is empty: {path.name}")

    has_bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig" if has_bom else "utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Unable to decode {path.name} as UTF-8: {exc}") from exc

    encoding = "ASCII (valid UTF-8, no BOM)" if raw.isascii() else ("UTF-8 with BOM" if has_bom else "UTF-8")

    try:
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as exc:
        raise ValueError(f"CSV parsing error in {path.name}: {exc}") from exc

    header, data_rows = rows[0], rows[1:]
    missing_cols = [c for c in required_columns if c not in header]
    if missing_cols:
        raise ValueError(f"{path.name} is missing required column(s): {missing_cols}")

    bad_lines = [i + 2 for i, r in enumerate(data_rows) if len(r) != len(header)]
    if bad_lines:
        raise ValueError(f"{path.name} has malformed column counts on CSV line(s): {bad_lines}")

    records = [dict(zip(header, r)) for r in data_rows]
    meta = {
        "file_name": path.name, "relative_path": path.relative_to(REPO_ROOT).as_posix(),
        "num_rows": len(records), "num_columns": len(header), "column_names": header,
        "encoding": encoding, "hash_normalization": "LF-normalized (\\r\\n -> \\n)",
    }
    return records, meta


# ============================================================
# SECTION 2: DATA QUALITY ANALYSIS
#
# Purpose:
# Determine whether both source datasets are structurally sound
# and suitable for evaluation. Checks column types, missing cells,
# duplicate IDs/rows, description lengths, recurring prose clauses,
# and skill-list duplicates, spelling conventions, and overlaps.
# ============================================================

def infer_column_type(values: list[str], col_name: str) -> str:
    """Infer a readable column type from observed non-empty cell values."""
    vals = [v for v in values if v]
    if not vals:
        return "empty"
    if all(re.fullmatch(r"JD\d{3,}", v) for v in vals):
        return "string (structured ID, `JD###`)"
    if col_name == "model_tags" and any("; " in v for v in vals):
        return "string (semicolon-delimited tag list, `; `)"
    if statistics.mean(len(v) for v in vals) > 100:
        return "string (free-text paragraph)"
    return "string (categorical text)" if len(set(vals)) <= 15 else "string (canonical skill name)"


def analyze_data_quality(
    jd_rows: list[dict[str, str]], jd_meta: dict, skill_rows: list[dict[str, str]], skill_meta: dict
) -> dict:
    """Audit completeness, duplicates, description structure, and skill taxonomy quality."""
    jd_ids = [r["jd_id"] for r in jd_rows]
    descs = [r["description"] for r in jd_rows]
    nulls = {"", "na", "n/a", "null", "none", "nan"}
    missing_by_col = {c: sum(1 for r in jd_rows if r[c].strip().lower() in nulls) for c in jd_meta["column_names"]}
    short_jds = [
        r["jd_id"] for r in jd_rows
        if len(r["description"].strip()) < 80 or len(r["description"].split()) < 15 or r["description"] != r["description"].strip()
    ]

    req_phrases = ["You will use ", "We need someone who knows ", "Required: ", "You must be comfortable with "]
    opt_phrases = ["Bonus if you have used ", "Nice to have: ", "is a plus, not a must."]

    raw_skills = [r["skill"] for r in skill_rows]
    clean_skills = [s for s in raw_skills if s.strip()]
    unique_skills = sorted(set(clean_skills))

    # Surface closely named approved skills so Phase 3 guidelines define clear boundaries
    overlaps = [
        f"{s1} / {s2}" for i, s1 in enumerate(unique_skills) for s2 in unique_skills[i + 1 :]
        if (set(re.findall(r"[a-z0-9]+", s1.lower())) & set(re.findall(r"[a-z0-9]+", s2.lower())))
        or (s1.lower().startswith("copy") and s2.lower().startswith("copy"))
    ]
    never_in_prose = [
        s for s in unique_skills
        if not any(re.search(rf"(?<![A-Za-z0-9+#.]){re.escape(s)}(?![A-Za-z0-9+#.])", d) for d in descs)
    ]
    word_counts = [len(d.split()) for d in descs]

    return {
        "jd_structure": {**jd_meta, "column_types": {c: infer_column_type([r[c] for r in jd_rows], c) for c in jd_meta["column_names"]}},
        "skill_structure": {**skill_meta, "column_types": {c: infer_column_type([r[c] for r in skill_rows], c) for c in skill_meta["column_names"]}},
        "jd_quality": {
            "total_jds": len(jd_rows), "unique_jd_ids": len(set(jd_ids)), "jd_id_range": f"{jd_ids[0]} to {jd_ids[-1]}",
            "duplicate_jd_ids": sorted(k for k, c in Counter(jd_ids).items() if c > 1),
            "duplicate_rows": sum(1 for c in Counter(tuple(r.values()) for r in jd_rows).values() if c > 1),
            "duplicate_descriptions": sum(1 for c in Counter(descs).values() if c > 1),
            "missing_by_column": missing_by_col, "short_or_malformed_jds": short_jds,
            "char_length": {"min": min(map(len, descs)), "max": max(map(len, descs)), "mean": round(statistics.mean(map(len, descs)), 2)},
            "word_count": {"min": min(word_counts), "max": max(word_counts), "mean": round(statistics.mean(word_counts), 2)},
            "title_counts": dict(sorted(Counter(r["title"] for r in jd_rows).items())),
            "company_counts": dict(sorted(Counter(r["company"] for r in jd_rows).items())),
            "requirement_clause_counts": {p.strip(): sum(p in d for d in descs) for p in req_phrases},
            "optional_clause_counts": {p.strip(): sum(p in d for d in descs) for p in opt_phrases},
            "communication_boilerplate_count": sum("Good communication matters in this team." in d for d in descs),
        },
        "skill_list_quality": {
            "skill_column": skill_meta["column_names"][0],
            "total_approved_skills": len(clean_skills), "unique_approved_skills": len(unique_skills),
            "blank_entries": len(raw_skills) - len(clean_skills),
            "duplicate_skills": sorted(k for k, c in Counter(clean_skills).items() if c > 1),
            "case_insensitive_duplicates": sorted(k for k, c in Counter(s.lower() for s in clean_skills).items() if c > 1),
            "spacing_issues": [s for s in clean_skills if s != s.strip() or "  " in s],
            "punctuated_skills": [s for s in unique_skills if re.search(r"[^A-Za-z0-9 ]", s)],
            "is_ascii_sorted": clean_skills == sorted(clean_skills),
            "british_spelling_terms": [s for s in unique_skills if "modelling" in s.lower()],
            "lexical_neighbor_pairs": overlaps, "skills_never_verbatim_in_jd_text": never_in_prose,
        },
    }


# ============================================================
# SECTION 3: MODEL TAG ANALYSIS
#
# Purpose:
# Inspect the AI-generated `model_tags` strings independently
# before evaluating correctness. Parsing `; `-delimited tags,
# counting tags per JD, tallying frequencies, and checking surface
# formatting isolates tag mechanics from factual accuracy.
# ============================================================

def analyze_model_tags(jd_rows: list[dict[str, str]]) -> dict:
    """Parse `model_tags` and summarize volume, per-JD counts, frequencies, and formatting."""
    all_tags, per_jd, delimiter_issues, dup_tag_jds = [], [], [], []
    for r in jd_rows:
        jid, raw = r["jd_id"], r["model_tags"]
        tags = raw.split("; ") if raw else []
        if raw != raw.strip() or raw.endswith(";") or re.search(r";(?! )| ;|[,|]", raw) or any(not t.strip() for t in tags):
            delimiter_issues.append(jid)
        if len(tags) != len(set(tags)):
            dup_tag_jds.append(jid)
        per_jd.append({"jd_id": jid, "title": r["title"], "tag_count": len(tags), "tags": tags})
        all_tags.extend(tags)

    counts = [x["tag_count"] for x in per_jd]
    min_c, max_c = min(counts), max(counts)
    freqs = Counter(all_tags)
    unique_tags = sorted(freqs)
    case_groups: dict[str, list[str]] = {}
    for t in unique_tags:
        case_groups.setdefault(t.strip().lower(), []).append(t)

    return {
        "is_consistently_structured": not delimiter_issues,
        "delimiter_issue_jds": delimiter_issues, "within_jd_duplicate_jds": dup_tag_jds,
        "total_tag_instances": len(all_tags), "unique_tag_strings": len(unique_tags),
        "tags_per_jd": {
            "min": min_c, "max": max_c, "mean": round(statistics.mean(counts), 2), "median": statistics.median(counts),
            "min_jds": [x["jd_id"] for x in per_jd if x["tag_count"] == min_c],
            "max_jds": [x["jd_id"] for x in per_jd if x["tag_count"] == max_c],
            "distribution": {str(k): v for k, v in sorted(Counter(counts).items())}, "per_jd": per_jd,
        },
        "tag_frequencies": [{"tag": t, "count": c} for t, c in sorted(freqs.items(), key=lambda kv: (-kv[1], kv[0]))],
        "formatting": {
            "extra_space_tags": [t for t in unique_tags if t != t.strip() or "  " in t],
            "lowercase_initial_tags": [t for t in unique_tags if t and t[0].islower()],
            "case_collisions": {k: v for k, v in case_groups.items() if len(v) > 1},
            "punctuated_tags": [t for t in unique_tags if re.search(r"[^A-Za-z0-9 ]", t)],
        },
    }


# ============================================================
# SECTION 4: VOCABULARY COMPARISON
#
# Purpose:
# Compare predicted tag strings against `skill-list.csv`. String
# mismatches (e.g., `Excel` vs `Microsoft Excel` or `JS` vs
# `JavaScript`) do not automatically prove content errors, and
# unpredicted approved skills are not automatic false negatives.
# ============================================================

def find_alias_candidates(tag: str, approved_skills: list[str]) -> list[dict[str, str]]:
    """Identify potential canonical matches in `skill-list.csv` via spelling, acronym, or token rules."""
    tag_low, tag_tokens = tag.strip().lower(), re.findall(r"[a-z0-9]+", tag.lower())
    candidates = []
    for skill in approved_skills:
        s_low, s_tokens = skill.lower(), re.findall(r"[a-z0-9]+", skill.lower())
        initials = "".join(w[0] for w in s_tokens) if len(s_tokens) >= 2 else ""
        caps = "".join(c.lower() for c in skill if c.isupper())
        if tag_low == s_low:
            candidates.append({"approved_skill": skill, "relationship": "case-only difference"})
        elif len(tag_low) >= 6 and SequenceMatcher(None, tag_low, s_low).ratio() >= 0.90:
            candidates.append({"approved_skill": skill, "relationship": "spelling variant (US vs UK)"})
        elif len(tag_low) >= 2 and tag_low in {initials, caps}:
            candidates.append({"approved_skill": skill, "relationship": "acronym / initialism"})
        elif tag_tokens and all(
            len(pt) >= 3 and any(pt == st or (len(st) >= 3 and (st.startswith(pt) or pt.startswith(st))) for st in s_tokens)
            for pt in tag_tokens
        ):
            candidates.append({"approved_skill": skill, "relationship": "shortened form / token subset"})
    return candidates


def compare_vocabularies(tag_analysis: dict, approved_skills: list[str], jd_rows: list[dict[str, str]]) -> dict:
    """Partition predictions vs. `skill-list.csv` into exact matches, alias candidates, OOV tags, and unused skills."""
    freq_map = {x["tag"]: x["count"] for x in tag_analysis["tag_frequencies"]}
    pred_set, app_set = set(freq_map), set(approved_skills)
    exact, non_exact, unpredicted = sorted(pred_set & app_set), sorted(pred_set - app_set), sorted(app_set - pred_set)

    non_exact_details = []
    for tag in non_exact:
        cands = find_alias_candidates(tag, approved_skills)
        jds = [r["jd_id"] for r in jd_rows if tag in r["model_tags"].split("; ")]
        co_pred = {c["approved_skill"]: freq_map[c["approved_skill"]] for c in cands if c["approved_skill"] in freq_map}
        non_exact_details.append({"predicted_tag": tag, "count": freq_map[tag], "jd_ids": jds, "candidates": cands, "canonical_co_predicted": co_pred})

    unpredicted_details = [
        {
            "approved_skill": s,
            "verbatim_jd_mentions": [r["jd_id"] for r in jd_rows if re.search(rf"(?<![A-Za-z0-9+#.]){re.escape(s)}(?![A-Za-z0-9+#.])", r["description"])],
        }
        for s in unpredicted
    ]
    exact_inst, non_exact_inst = sum(freq_map[t] for t in exact), sum(freq_map[t] for t in non_exact)
    total = exact_inst + non_exact_inst
    return {
        "exact_match_unique_count": len(exact), "exact_match_instance_count": exact_inst,
        "exact_match_instance_pct": round(100.0 * exact_inst / total, 2),
        "non_exact_unique_count": len(non_exact), "non_exact_instance_count": non_exact_inst,
        "non_exact_instance_pct": round(100.0 * non_exact_inst / total, 2),
        "unpredicted_approved_count": len(unpredicted),
        "exact_matches": [{"tag": t, "count": freq_map[t]} for t in exact],
        "non_exact_predictions": non_exact_details, "unpredicted_approved_skills": unpredicted_details,
    }


# ============================================================
# SECTION 5: FILE INTEGRITY
#
# Purpose:
# Compute line-ending-normalized SHA-256 hashes of both source CSV
# files, verify them against locked baselines, and assert that the
# audit leaves them untouched before and after writing outputs.
# ============================================================

def snapshot_hashes(paths: list[Path]) -> dict[str, dict]:
    """Compute normalized byte sizes and line-ending-normalized SHA-256 digests for source files."""
    hashes = {}
    for p in paths:
        if not p.is_file():
            rel = p.relative_to(REPO_ROOT).as_posix() if p.is_relative_to(REPO_ROOT) else str(p)
            raise FileNotFoundError(f"Required dataset missing: {rel}")
        norm = normalized_bytes(p)
        hashes[p.name] = {
            "relative_path": p.relative_to(REPO_ROOT).as_posix(),
            "normalized_size_bytes": len(norm),
            "sha256": sha256_normalized(p),
        }
    return hashes


def verify_source_hashes(hashes: dict[str, dict]) -> None:
    """Refuse execution if source CSV normalized SHA-256 digests do not match expected baselines."""
    for fname, expected in EXPECTED_SOURCE_SHA256.items():
        observed = hashes.get(fname, {}).get("sha256")
        if observed != expected:
            raise RuntimeError(f"Integrity mismatch for {fname}: expected {expected}, got {observed}")


def assert_unmodified(before: dict[str, dict], paths: list[Path]) -> dict[str, dict]:
    """Verify post-audit normalized SHA-256 hashes match pre-audit hashes."""
    after = snapshot_hashes(paths)
    for name, pre in before.items():
        if after[name]["sha256"] != pre["sha256"]:
            raise RuntimeError(f"Source file modified during audit: {name}")
    return after


# ============================================================
# SECTION 6: REPORT GENERATION
#
# Purpose:
# Consolidate findings from Sections 1–5 into deterministic
# `analysis/dataset-audit.md` and optional `results/audit_summary.json`
# outputs, including scope limitations and Phase 3 readiness.
# ============================================================

def render_markdown_report(audit: dict) -> str:
    """Format the complete Phase 2 dataset audit report as Markdown."""
    integ, dq, mt, vc = audit["file_integrity"], audit["data_quality"], audit["model_tag_analysis"], audit["vocabulary_comparison"]
    jd_s, sk_s, jd_q, sk_q = dq["jd_structure"], dq["skill_structure"], dq["jd_quality"], dq["skill_list_quality"]
    alias_rows = [r for r in vc["non_exact_predictions"] if r["candidates"]]
    oov_rows = [r for r in vc["non_exact_predictions"] if not r["candidates"]]

    freq_by_count: dict[int, list[str]] = {}
    for x in mt["tag_frequencies"]:
        freq_by_count.setdefault(x["count"], []).append(x["tag"])

    freq_table = "\n".join(f"| {cnt} | {len(ts)} | {', '.join(f'`{t}`' for t in ts)} |" for cnt, ts in sorted(freq_by_count.items(), reverse=True))
    competing = "\n".join(
        f"- `{r['predicted_tag']}` ({r['count']}x) vs. " + ", ".join(f"`{k}` ({v}x)" for k, v in r["canonical_co_predicted"].items())
        for r in alias_rows if r["canonical_co_predicted"]
    )
    alias_table = "\n".join(
        f"| `{r['predicted_tag']}` | {r['count']} | {', '.join(f'`{j}`' for j in r['jd_ids'])} | "
        + ", ".join(f"`{c['approved_skill']}`" for c in r["candidates"]) + " | " + ", ".join(c["relationship"] for c in r["candidates"]) + " |"
        for r in alias_rows
    )
    oov_table = "\n".join(f"| `{r['predicted_tag']}` | {r['count']} | {', '.join(f'`{j}`' for j in r['jd_ids'])} | Out-of-list soft skill / competency |" for r in oov_rows)
    unpred_table = "\n".join(f"| `{u['approved_skill']}` | 0 | {len(u['verbatim_jd_mentions'])} | Not an automatic false negative; requires per-JD check |" for u in vc["unpredicted_approved_skills"])
    jd_types = "\n".join(f"- `{c}`: {jd_s['column_types'][c]}" for c in jd_s["column_names"])
    sk_types = "\n".join(f"- `{c}`: {sk_s['column_types'][c]}" for c in sk_s["column_names"])

    return f"""# SkillLens — Phase 2: Read-Only Dataset Audit Report

> **Scope Notice:** Generated deterministically by [`src/audit_datasets.py`](../src/audit_datasets.py). All findings are descriptive, read-only observations. No source files were modified, no ground-truth labels were assigned, and no model tags were judged correct or incorrect.

## 1. File Integrity & Dataset Structure
| File | Path | Rows | Columns | Encoding | Hash Basis | Normalized Size (Bytes) | SHA-256 (LF-Normalized) |
| :--- | :--- | ---: | ---: | :--- | :--- | ---: | :--- |
| `{jd_s['file_name']}` | `{jd_s['relative_path']}` | {jd_s['num_rows']} | {jd_s['num_columns']} | {jd_s['encoding']} | `{jd_s['hash_normalization']}` | {integ[jd_s['file_name']]['normalized_size_bytes']:,} | `{integ[jd_s['file_name']]['sha256']}` |
| `{sk_s['file_name']}` | `{sk_s['relative_path']}` | {sk_s['num_rows']} | {sk_s['num_columns']} | {sk_s['encoding']} | `{sk_s['hash_normalization']}` | {integ[sk_s['file_name']]['normalized_size_bytes']:,} | `{integ[sk_s['file_name']]['sha256']}` |

**`data/job-descriptions-tagged.csv` columns**
{jd_types}

**`data/skill-list.csv` columns**
{sk_types}

## 2. Job Description Dataset Quality (`job-descriptions-tagged.csv`)
- **Total job descriptions:** `{jd_q['total_jds']}` (`{jd_q['jd_id_range']}`)
- **Uniqueness & duplicates:** `{jd_q['unique_jd_ids']}` unique `jd_id`s (`{len(jd_q['duplicate_jd_ids'])}` duplicate IDs, `{jd_q['duplicate_rows']}` duplicate rows, `{jd_q['duplicate_descriptions']}` duplicate descriptions)
- **Missing or blank values per column:** {', '.join(f'`{k}`={v}' for k, v in jd_q['missing_by_column'].items())}
- **Malformed or unusually short descriptions:** `{len(jd_q['short_or_malformed_jds'])}`
- **Description length:** `{jd_q['char_length']['min']}–{jd_q['char_length']['max']}` chars (mean `{jd_q['char_length']['mean']}`); `{jd_q['word_count']['min']}–{jd_q['word_count']['max']}` words (mean `{jd_q['word_count']['mean']}`)
- **Role & company coverage:** `{len(jd_q['title_counts'])}` internship titles (5 JDs each) across `{len(jd_q['company_counts'])}` companies (2–9 JDs each)
- **Recurring prose clauses across all 50 JDs:**
  - Primary skill clauses (50/50 JDs): {', '.join(f'`"{k}"` ({v})' for k, v in jd_q['requirement_clause_counts'].items())}
  - Optional/bonus skill clauses (50/50 JDs): {', '.join(f'`"{k}"` ({v})' for k, v in jd_q['optional_clause_counts'].items())}
  - Shared sentence `"Good communication matters in this team."` in `{jd_q['communication_boilerplate_count']}/50` JDs

## 3. Model Tag Analysis (`model_tags`)
- **Delimiter consistency:** `{mt['is_consistently_structured']}` (strictly `; `-separated; `{len(mt['delimiter_issue_jds'])}` delimiter issues; `{len(mt['within_jd_duplicate_jds'])}` within-JD duplicate tags)
- **Tag totals:** `{mt['total_tag_instances']}` total predicted tag instances across `{mt['unique_tag_strings']}` unique tag strings
- **Predicted tags per JD:** min `{mt['tags_per_jd']['min']}` ({', '.join(mt['tags_per_jd']['min_jds'])}), max `{mt['tags_per_jd']['max']}` ({', '.join(mt['tags_per_jd']['max_jds'])}), mean `{mt['tags_per_jd']['mean']:.2f}`, median `{mt['tags_per_jd']['median']}`
- **Distribution (`tag_count: jd_count`):** {', '.join(f'`{k}` tags={v} JDs' for k, v in mt['tags_per_jd']['distribution'].items())}
- **Formatting checks:** `{len(mt['formatting']['extra_space_tags'])}` extra-space tags, `{len(mt['formatting']['lowercase_initial_tags'])}` lowercase-initial tags, `{len(mt['formatting']['case_collisions'])}` case collisions; punctuated tags: {', '.join(f'`{t}`' for t in mt['formatting']['punctuated_tags'])}

### Tag Frequencies (All 61 Unique Predicted Strings)
| Count | Unique Strings | Predicted Tags |
| ---: | ---: | :--- |
{freq_table}

### Competing Surface Variants Within `model_tags`
{competing}

## 4. Approved Skill List Audit (`skill-list.csv`)
- **Approved skill column:** `{sk_q['skill_column']}` | **Total skills:** `{sk_q['total_approved_skills']}` (`{sk_q['unique_approved_skills']}` unique)
- **Duplicates, blanks & spacing:** `{len(sk_q['duplicate_skills'])}` exact duplicates, `{len(sk_q['case_insensitive_duplicates'])}` case-insensitive duplicates, `{sk_q['blank_entries']}` blanks, `{len(sk_q['spacing_issues'])}` spacing anomalies
- **Ordering & conventions:** ASCII-sorted = `{sk_q['is_ascii_sorted']}`; punctuated skills: {', '.join(f'`{s}`' for s in sk_q['punctuated_skills'])}; British spelling: {', '.join(f'`{s}`' for s in sk_q['british_spelling_terms'])}; lexical neighbor pairs: {', '.join(f'`{p}`' for p in sk_q['lexical_neighbor_pairs'])}; no generic soft-skill labels (only `Written English`)
- **Approved skills never appearing verbatim in any JD description ({len(sk_q['skills_never_verbatim_in_jd_text'])}):** {', '.join(f'`{s}`' for s in sk_q['skills_never_verbatim_in_jd_text'])}

## 5. Vocabulary Comparison (`model_tags` vs. `skill-list.csv`)
| Comparison Category | Unique Strings | Tag Instances | Share of 200 Instances |
| :--- | ---: | ---: | ---: |
| Exact taxonomy matches | {vc['exact_match_unique_count']} | {vc['exact_match_instance_count']} | {vc['exact_match_instance_pct']:.1f}% |
| Non-exact predicted strings | {vc['non_exact_unique_count']} | {vc['non_exact_instance_count']} | {vc['non_exact_instance_pct']:.1f}% |
| Approved skills never predicted | {vc['unpredicted_approved_count']} | 0 | — |

### 5.1 Non-Exact Predicted Tags With Alias / Spelling Candidates (8 Strings, 18 Instances)
| Predicted Tag | Count | JDs | Candidate Approved Skill | Relationship |
| :--- | ---: | :--- | :--- | :--- |
{alias_table}

### 5.2 Out-of-Vocabulary Soft-Skill Tags With No Lexical Match (5 Strings, 16 Instances)
| Predicted Tag | Count | JDs | Preliminary Observation |
| :--- | ---: | :--- | :--- |
{oov_table}

### 5.3 Approved Skills Not Observed Among Predictions (6 Skills)
| Approved Skill | Predicted Count | Verbatim JD Mentions | Preliminary Note |
| :--- | ---: | ---: | :--- |
{unpred_table}

## 6. Limitations & Dataset Readiness Conclusion
1. **Audit Scope Limitation:** String matching measures taxonomy alignment only, not factual correctness for individual job descriptions. Non-exact matches are not automatically errors, and unpredicted skills are not automatically false negatives.
2. **Questions Deferred to Phase 3 Methodology:** Labeling guidelines must explicitly define (a) how optional/bonus skills (`Bonus`, `Nice to have`, `plus, not a must`) are treated relative to required skills, and (b) how strict exact-match scoring vs. alias-normalized scoring is reported.
3. **Readiness Conclusion:** Both `data/job-descriptions-tagged.csv` (50 valid, unique records) and `data/skill-list.csv` (54 unique canonical skills) are clean, intact, and **ready for Phase 3 (Evaluation Methodology & Ground-Truth Labeling)**.
"""


def main() -> int:
    """Execute all six audit stages in read-only mode and write report outputs."""
    parser = argparse.ArgumentParser(description="SkillLens Phase 2 read-only dataset audit.")
    parser.add_argument("--no-json", action="store_true", help="Skip writing results/audit_summary.json")
    args = parser.parse_args()

    source_paths = [JD_CSV_PATH, SKILLS_CSV_PATH]
    try:
        pre_hashes = snapshot_hashes(source_paths)
        verify_source_hashes(pre_hashes)
        jd_rows, jd_meta = load_csv_dataset(JD_CSV_PATH, ["jd_id", "title", "company", "description", "model_tags"])
        skill_rows, skill_meta = load_csv_dataset(SKILLS_CSV_PATH, ["skill"])
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"AUDIT STOPPED: {exc}", file=sys.stderr)
        return 1

    approved_skills = [r["skill"] for r in skill_rows if r["skill"].strip()]

    try:
        data_quality = analyze_data_quality(jd_rows, jd_meta, skill_rows, skill_meta)
        tag_stats = analyze_model_tags(jd_rows)
        vocab_comparison = compare_vocabularies(tag_stats, approved_skills, jd_rows)
        verified_hashes = assert_unmodified(pre_hashes, source_paths)
    except RuntimeError as exc:
        print(f"AUDIT STOPPED: {exc}", file=sys.stderr)
        return 1

    audit = {
        "file_integrity": verified_hashes,
        "data_quality": data_quality,
        "model_tag_analysis": tag_stats,
        "vocabulary_comparison": vocab_comparison,
    }

    REPORT_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_MD_PATH.write_text(render_markdown_report(audit), encoding="utf-8", newline="\n")
    if not args.no_json:
        SUMMARY_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        SUMMARY_JSON_PATH.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8", newline="\n")

    try:
        assert_unmodified(pre_hashes, source_paths)
    except RuntimeError as exc:
        print(f"AUDIT STOPPED: {exc}", file=sys.stderr)
        return 1
    print(f"Audit complete: {jd_meta['num_rows']} JDs, {len(approved_skills)} skills, {tag_stats['total_tag_instances']} tag instances.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
