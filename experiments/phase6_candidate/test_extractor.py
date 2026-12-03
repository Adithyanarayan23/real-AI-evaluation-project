"""Stress tests for the Phase 6 deterministic candidate extractor (`run_candidate_experiment.py`).

Run directly with:
    python experiments/phase6_candidate/test_extractor.py
"""

import json
import sys
from pathlib import Path

EXP_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXP_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

from experiments.phase6_candidate import run_candidate_experiment as cand
from src import evaluate_model as base_eval


def _extract(
    description: str,
    title: str = "Software Intern",
    company: str = "Acme Corp",
    use_dataset_specific_rules: bool = False,
) -> dict:
    config = json.loads(cand.CONFIG_PATH.read_text(encoding="utf-8"))
    _, approved_skills, alias_map, _ = base_eval.load_evaluation_inputs()
    matcher = cand.build_taxonomy_matcher(approved_skills, alias_map)
    raw = cand.extract_two_tier_raw(
        {"jd_id": "STRESS", "title": title, "company": company, "description": description},
        matcher,
        config,
        use_dataset_specific_rules=use_dataset_specific_rules,
    )
    return cand.validate_structured_prediction(raw, description, approved_skills, alias_map, jd_title=title)


def test_verb_excel_does_not_match_microsoft_excel() -> None:
    res = _extract("You will excel at Python and SQL in this internship.")
    assert "Microsoft Excel" not in res["combined_canonical_skills"], res
    assert res["required_skills"] == ["Python", "SQL"], res


def test_r_and_d_does_not_match_r() -> None:
    res = _extract("Join our R&D team to build tools with Python.")
    assert "R" not in res["combined_canonical_skills"], res
    assert res["required_skills"] == ["Python"], res


def test_postgres_sql_single_canonical_match() -> None:
    res = _extract("You must be comfortable with postgres sql and Docker.")
    assert "PostgreSQL" in res["required_skills"], res
    assert "SQL" not in res["combined_canonical_skills"], f"Double-matched SQL alongside PostgreSQL: {res}"
    assert res["required_skills"] == ["PostgreSQL", "Docker"], res


def test_title_only_skill_gets_required_and_title_only_basis() -> None:
    res_header = _extract(
        "Join Orbit Logistics as a Python Developer Intern for 3 months (remote). You will maintain backend services.",
        title="Python Developer Intern",
        company="Orbit Logistics",
    )
    assert res_header["required_skills"] == ["Python"], res_header
    assert res_header["title_only_skills"] == ["Python"], res_header
    assert "SAP" not in res_header["combined_canonical_skills"], res_header
    assert any(ev["canonical_skill"] == "Python" and ev["basis"] == "title_only" for ev in res_header["evidence"]), res_header

    res_title_only = _extract(
        "We are looking for an intern to build interactive user interfaces.",
        title="React Developer Intern",
        company="Kite Learning",
    )
    assert res_title_only["required_skills"] == ["React"], res_title_only
    assert res_title_only["title_only_skills"] == ["React"], res_title_only
    assert res_title_only["evidence"][0]["basis"] == "title_only", res_title_only


def test_body_optional_overrides_title_skill_in_all_modes() -> None:
    for ds_mode in (False, True):
        res = _extract(
            "Pebble Health needs a Machine Learning Intern for 4 months. Required: Python and Statistics. Nice to have: Machine Learning.",
            title="Machine Learning Intern",
            company="Pebble Health",
            use_dataset_specific_rules=ds_mode,
        )
        assert res["required_skills"] == ["Python", "Statistics"], (ds_mode, res)
        assert res["optional_skills"] == ["Machine Learning"], (ds_mode, res)
        assert res["title_only_skills"] == [], (ds_mode, res)


def test_broadened_general_optional_cues() -> None:
    res_extra = _extract("Required: Python and SQL. Extra credit for Pandas.")
    assert res_extra["required_skills"] == ["Python", "SQL"], res_extra
    assert res_extra["optional_skills"] == ["Pandas"], res_extra

    res_adv = _extract("Required: SQL and Microsoft Excel. Familiarity with Tableau would be an advantage.")
    assert res_adv["required_skills"] == ["SQL", "Microsoft Excel"], res_adv
    assert res_adv["optional_skills"] == ["Tableau"], res_adv


def test_bulleted_newline_and_plural_text() -> None:
    desc = (
        "Responsibilities & Requirements:\n"
        "- Build REST API endpoints with Node.js\n"
        "* Query data in PostgreSQL\n"
        "• Nice to have: Docker\n"
        "Stipend: Rs 15,000 a month."
    )
    res = _extract(desc)
    assert res["required_skills"] == ["REST APIs", "Node.js", "PostgreSQL"], res
    assert res["optional_skills"] == ["Docker"], res


def test_lowercase_skills_and_coordinated_short_tokens() -> None:
    res = _extract("Required: python, sql, node, and git for daily development.")
    assert res["required_skills"] == ["Python", "SQL", "Node.js", "Git"], res


def test_preferred_not_required_stays_optional() -> None:
    res = _extract("Required: Python and SQL. Tableau is preferred, not required.")
    assert res["required_skills"] == ["Python", "SQL"], res
    assert res["optional_skills"] == ["Tableau"], res


def test_hard_negation_and_without_clause_handling() -> None:
    res_neg = _extract("You will use Python every day. No prior experience with Docker needed.")
    assert res_neg["required_skills"] == ["Python"], res_neg
    assert "Docker" not in res_neg["combined_canonical_skills"], res_neg

    res_without = _extract("You will deploy services with Python and Docker without manual intervention.")
    assert res_without["required_skills"] == ["Python", "Docker"], res_without


def test_mixed_sentence_subclause_tiering() -> None:
    res = _extract("You will use Python and SQL daily, but Nice to have: Tableau.")
    assert res["required_skills"] == ["Python", "SQL"], res
    assert res["optional_skills"] == ["Tableau"], res


def test_paraphrase_not_extracted_known_limitation() -> None:
    res = _extract(
        "You will write guides, blog posts, and product pages for customers.",
        title="Editorial Intern",
    )
    assert res["combined_canonical_skills"] == [], res


def main() -> int:
    tests = [
        test_verb_excel_does_not_match_microsoft_excel,
        test_r_and_d_does_not_match_r,
        test_postgres_sql_single_canonical_match,
        test_title_only_skill_gets_required_and_title_only_basis,
        test_body_optional_overrides_title_skill_in_all_modes,
        test_broadened_general_optional_cues,
        test_bulleted_newline_and_plural_text,
        test_lowercase_skills_and_coordinated_short_tokens,
        test_preferred_not_required_stays_optional,
        test_hard_negation_and_without_clause_handling,
        test_mixed_sentence_subclause_tiering,
        test_paraphrase_not_extracted_known_limitation,
    ]
    for fn in tests:
        fn()
    print(f"All {len(tests)} candidate extractor stress tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
