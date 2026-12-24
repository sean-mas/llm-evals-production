import json

import pytest

from llm_evals import portfolio, scenario, story


def test_kappa_gives_no_credit_for_always_saying_pass():
    assert story.kappa([("pass", "pass")] * 17 + [("fail", "pass")] * 3) == pytest.approx(0)
    assert story.kappa([("pass", "pass"), ("fail", "fail")]) == 1


def test_refresh_comparison_is_recomputed_and_rejects_other_evidence():
    facts = json.loads(scenario.KNOWLEDGE_FACTS.read_text())
    expected = scenario.knowledge_fact_comparison(facts)
    for row in facts["rows"]:
        row["coverage"] = 1.0  # a stored score must not matter, only the per-fact codes
    assert scenario.knowledge_fact_comparison(facts) == expected
    with pytest.raises(ValueError, match="every changed question"):
        scenario.knowledge_fact_comparison({**facts, "rows": facts["rows"][1:]})
    with pytest.raises(ValueError, match="recorded answers"):
        scenario.knowledge_fact_comparison({**facts, "answers_sha256": "other"})


def test_refused_refresh_answers_earn_no_credit():
    rows = json.loads(scenario.KNOWLEDGE_FACTS.read_text())["rows"]
    assert all("P" not in r["codes"] for r in rows if r["status"] != "answered")


def test_readme_and_chart_match_the_recorded_runs():
    weeks = scenario.read("m5-scenario")["weeks"]
    semantic = portfolio.verified_semantic_score(
        scenario.read("m3-fact-v2"), scenario.read("fact-v2-validation")
    )
    groups = story.coverage_groups(semantic, weeks)
    block = story.readme_block(groups, story.grader_trust(weeks), weeks, story.scorer_attempts())
    assert "\n".join(block) in story.README.read_text()
    assert story.CHART.read_text() == story.chart(groups)


def test_readme_explains_the_same_process_as_the_slides():
    readme = story.README.read_text()
    assert all(f"| **{step}** | {example} |" in readme for step, example in story.PROCESS)
