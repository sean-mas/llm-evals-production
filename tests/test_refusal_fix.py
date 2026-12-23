import json

import pytest

from llm_evals import assistant, baseline, refusal_fix, system_config
from llm_evals import refusal_fix as fix


def options(*pairs):
    return [{"threshold": -i, "answered": a, "off_topic_answered": o} for i, (a, o) in enumerate(pairs)]


def test_choice_allows_one_more_off_topic_answer_and_prefers_the_strictest_tie():
    assert fix.choose(options((38, 1), (41, 2), (41, 2), (45, 3)))["threshold"] == -1


def unseen(**changes):
    good = {
        "answered": {"interval95": [0.1, 0.3]},
        "coverage": {"interval95": [0.1, 0.3]},
        "facts_ungraded": 0,
        "claims_ungraded": 0,
        "off_topic": {"n": 30, "before": 1, "after": 2},
        "new_claims": {"supported": 9, "claims": 10},
    }
    return {**good, **changes}


def test_checks_follow_the_written_rule():
    assert all(fix.unseen_checks(unseen()).values())
    worse = fix.unseen_checks(unseen(off_topic={"n": 30, "before": 1, "after": 3}))
    assert worse["off_topic_still_refused"] is False
    assert fix.unseen_checks(unseen(claims_ungraded=1))["new_answers_supported"] is None


def test_an_unmeasured_check_never_approves():
    assert fix.decide({"a": True, "b": None}) == "pending"
    assert fix.decide({"a": False, "b": None}) == "reject"
    assert fix.decide({"a": True, "b": True}) == "adopt"


def test_recorded_decision_is_rebuilt_from_saved_answers(monkeypatch):
    saved = json.loads(refusal_fix.REPORT.read_text())
    monkeypatch.setattr(baseline, "write", lambda *a: None)
    assert json.loads(json.dumps(fix.report())) == saved


def test_question_sets_do_not_repeat():
    seen = [q["question"].lower() for name in fix.FIXTURES for q in fix.questions(name)]
    golden = json.loads((fix.DATA / "golden/candidates.json").read_text())["items"]
    assert len(seen) == len(set(seen))
    assert not set(seen) & {i["question"].lower() for i in golden}


@pytest.mark.parametrize(("floor", "called"), [(-5.0, True), (-1.0, False)])
def test_second_look_uses_the_stricter_prompt_only_above_its_floor(monkeypatch, floor, called):
    row = json.loads(fix.run_path("fresh").read_text())["rows"]
    row = next(r for r in row if -5 < r["answer"]["retrieval"]["gate"]["top_score"] < -1)
    question = row["answer"]["question"]
    index = baseline.RecordedIndex(
        {row["id"]: row["answer"]["retrieval"]}, [{"id": row["id"], "question": question}]
    )
    prompts = []

    def fake(gen, prompt):
        prompts.append(prompt)
        return assistant.llm.Reply("Yes [S1].", "fake", 1, 1, 0.1, cached=False)

    monkeypatch.setattr(assistant, "generate", fake)
    answer = assistant.Assistant(fix.second_config(floor), index).ask(question)
    assert (answer.status == "answered") is called
    assert all("The search was unsure" in p for p in prompts) and bool(prompts) is called


def test_production_has_no_second_look():
    assert "second_look" not in system_config.load()["gate"]
