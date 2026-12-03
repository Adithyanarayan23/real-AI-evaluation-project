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
    # Note: "Angular" is NOT in the 54-skill data/skill-list.csv taxonomy, so against the real
    # 54-skill taxonomy only in-taxonomy "React" survives closed-taxonomy validation; when "Angular"
    # is present in the passed-in taxonomy set, both "React" and "Angular" inherit tier="required".
    res_angular_54 = _extract("Knowledge of React or Angular required.")
    assert res_angular_54["required_skills"] == ["React"], res_angular_54

    config = json.loads(cand.CONFIG_PATH.read_text(encoding="utf-8"))
    _, approved_54, alias_map, _ = base_eval.load_evaluation_inputs()
    augmented_tax = set(approved_54) | {"Angular"}
    matcher_aug = cand.build_taxonomy_matcher(augmented_tax, alias_map)
    d = "Knowledge of React or Angular required."
    raw_aug = cand.extract_two_tier_raw(
        {"jd_id": "T", "title": "Dev Intern", "company": "Acme", "description": "Acme wants a Dev Intern. " + d},
        matcher_aug,
        config,
        use_dataset_specific_rules=False,
    )
    val_aug = cand.validate_structured_prediction(raw_aug, d, augmented_tax, alias_map, jd_title="Dev Intern")
    assert val_aug["required_skills"] == ["React", "Angular"] and val_aug["optional_skills"] == [], val_aug


def test_react_or_typescript_required_list() -> None:
    res = _extract("Knowledge of React or TypeScript required.")
    assert res["required_skills"] == ["React", "TypeScript"], res
    assert res["optional_skills"] == [], res


def test_comma_and_list_all_required() -> None:
    res = _extract("SQL, Python and Git are required.")
    assert res["required_skills"] == ["SQL", "Python", "Git"], res
    assert res["optional_skills"] == [], res


def test_or_list_is_a_plus_both_optional() -> None:
    res = _extract("Looker or Tableau is a plus.")
    assert res["required_skills"] == [], res
    assert res["optional_skills"] == ["Looker", "Tableau"], res


def test_slash_list_inherits_tier() -> None:
    res_req = _extract("Experience with HTML/CSS/JavaScript is required.")
    assert res_req["required_skills"] == ["HTML", "CSS", "JavaScript"], res_req

    res_opt = _extract("Familiarity with Power BI / Tableau is a bonus.")
    assert res_opt["optional_skills"] == ["Power BI", "Tableau"], res_opt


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


def test_general_bonus_prepositional_and_conditional_vs_compensation() -> None:
    res_for = _extract("Required: SQL and Python. Bonus for Docker or Kubernetes experience.")
    assert res_for["required_skills"] == ["SQL", "Python"], res_for
    assert res_for["optional_skills"] == ["Docker", "Kubernetes"], res_for

    res_if = _extract("Required: React and TypeScript. Bonus if familiar with Figma.")
    assert res_if["required_skills"] == ["React", "TypeScript"], res_if
    assert res_if["optional_skills"] == ["Figma"], res_if

    res_to = _extract("Required: Python. Bonus to have PyTorch experience.")
    assert res_to["required_skills"] == ["Python"], res_to
    assert res_to["optional_skills"] == ["PyTorch"], res_to

    # Compensation "Performance bonus..." must not misclassify required skills or leak optionality
    res_comp = _extract("You will use Python and SQL daily. Performance bonus after 6 months.")
    assert res_comp["required_skills"] == ["Python", "SQL"], res_comp
    assert res_comp["optional_skills"] == [], res_comp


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
        test_react_or_typescript_required_list,
        test_comma_and_list_all_required,
        test_or_list_is_a_plus_both_optional,
        test_slash_list_inherits_tier,
        test_broadened_general_optional_cues_and_parenthetical,
        test_general_bonus_prepositional_and_conditional_vs_compensation,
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
