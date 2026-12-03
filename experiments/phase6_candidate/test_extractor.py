"""Stress tests for the Phase 6 deterministic candidate extractor (`run_candidate_experiment.py`).

Run with:
    python -m experiments.phase6_candidate.test_extractor
"""

import json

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


def test_negation_scopes_exclude_negated_skills() -> None:
    res_but_not = _extract("Experience with Java, but not JavaScript.")
    assert res_but_not["required_skills"] == ["Java"], res_but_not
    assert "JavaScript" not in res_but_not["combined_canonical_skills"], res_but_not

    res_without_skill = _extract("Build backend services with Python without Docker, then deploy.")
    assert res_without_skill["required_skills"] == ["Python"], res_without_skill
    assert "Docker" not in res_without_skill["combined_canonical_skills"], res_without_skill

    res_excluding = _extract("Required: SQL and Python, excluding R.")
    assert res_excluding["required_skills"] == ["SQL", "Python"], res_excluding
    assert "R" not in res_excluding["combined_canonical_skills"], res_excluding

    res_post_neg = _extract("You will use Python daily. Kubernetes is not required.")
    assert res_post_neg["required_skills"] == ["Python"], res_post_neg
    assert "Kubernetes" not in res_post_neg["combined_canonical_skills"], res_post_neg


def test_or_and_coordinated_lists_inherit_tier() -> None:
    # Note: Angular is not in the 54-skill taxonomy, so test both (a) "React or Angular required"
    # (extracts in-taxonomy React cleanly without crashing on out-of-taxonomy Angular) and
    # (b) two in-taxonomy skills ("Knowledge of React or TypeScript required", "Nice to have: Looker or Tableau").
    res_angular = _extract("Knowledge of React or Angular required.")
    assert res_angular["required_skills"] == ["React"], res_angular

    res_req_or = _extract("Knowledge of React or TypeScript required.")
    assert res_req_or["required_skills"] == ["React", "TypeScript"], res_req_or

    res_opt_or = _extract("Required: SQL. Familiarity with Looker or Tableau is welcome.")
    assert res_opt_or["required_skills"] == ["SQL"], res_opt_or
    assert res_opt_or["optional_skills"] == ["Looker", "Tableau"], res_opt_or


def test_broadened_general_optional_cues_and_parenthetical() -> None:
    res_extra = _extract("Required: Python and SQL. Extra credit for Pandas.")
    assert res_extra["required_skills"] == ["Python", "SQL"], res_extra
    assert res_extra["optional_skills"] == ["Pandas"], res_extra

    res_adv = _extract("Required: SQL and Microsoft Excel. Familiarity with Tableau would be an advantage.")
    assert res_adv["required_skills"] == ["SQL", "Microsoft Excel"], res_adv
    assert res_adv["optional_skills"] == ["Tableau"], res_adv

    res_nice_bonus = _extract("Required: SQL. Looker knowledge is a nice bonus.")
    assert res_nice_bonus["required_skills"] == ["SQL"], res_nice_bonus
    assert res_nice_bonus["optional_skills"] == ["Looker"], res_nice_bonus

    res_not_essential = _extract("Required: Python. Not essential, but useful: Tableau.")
    assert res_not_essential["required_skills"] == ["Python"], res_not_essential
    assert res_not_essential["optional_skills"] == ["Tableau"], res_not_essential

    res_not_essential_no_comma = _extract("Required: Python. Not essential but useful: Tableau.")
    assert res_not_essential_no_comma["required_skills"] == ["Python"], res_not_essential_no_comma
    assert res_not_essential_no_comma["optional_skills"] == ["Tableau"], res_not_essential_no_comma

    res_paren = _extract("Skills: SQL, Git, and Python (preferred).")
    assert res_paren["required_skills"] == ["SQL", "Git"], res_paren
    assert res_paren["optional_skills"] == ["Python"], res_paren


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


def test_hard_negation_and_without_non_skill_clause() -> None:
    res_neg = _extract("You will use Python every day. No prior experience with Docker needed.")
    assert res_neg["required_skills"] == ["Python"], res_neg
    assert "Docker" not in res_neg["combined_canonical_skills"], res_neg

    # Non-skill noun after "without" does not block earlier skills in the sentence
    res_without = _extract("You will deploy services with Python and Docker without manual intervention.")
    assert res_without["required_skills"] == ["Python", "Docker"], res_without


def test_mixed_sentence_subclause_tiering() -> None:
    res = _extract("You will use Python and SQL daily, but Nice to have: Tableau.")
    assert res["required_skills"] == ["Python", "SQL"], res
    assert res["optional_skills"] == ["Tableau"], res


def test_paraphrase_not_extracted_known_limitation() -> None:
    # Known limitation: pure paraphrases ("query relational databases", "write guides and product pages")
    # are NOT extracted by the deterministic regex proof of concept.
    res = _extract(
        "You will query relational databases and write guides and product pages for customers.",
        title="Operations Intern",
    )
    assert res["combined_canonical_skills"] == [], res


def main() -> int:
    tests = [
        test_verb_excel_does_not_match_microsoft_excel,
        test_r_and_d_does_not_match_r,
        test_postgres_sql_single_canonical_match,
        test_title_only_skill_gets_required_and_title_only_basis,
        test_body_optional_overrides_title_skill_in_all_modes,
        test_negation_scopes_exclude_negated_skills,
        test_or_and_coordinated_lists_inherit_tier,
        test_broadened_general_optional_cues_and_parenthetical,
        test_bulleted_newline_and_plural_text,
        test_lowercase_skills_and_coordinated_short_tokens,
        test_preferred_not_required_stays_optional,
        test_hard_negation_and_without_non_skill_clause,
        test_mixed_sentence_subclause_tiering,
        test_paraphrase_not_extracted_known_limitation,
    ]
    for fn in tests:
        fn()
    print(f"All {len(tests)} candidate extractor stress tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
