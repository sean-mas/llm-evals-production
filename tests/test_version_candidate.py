from llm_evals.version_candidate import choose_answer


def test_guard_preserves_refusals_and_rejects_invalid_replacements():
    refuse, good, bad = ({"status": status} for status in ("abstained", "answered", "rejected"))
    better = {"status": "answered", "text": "better"}
    assert choose_answer(refuse, better) is refuse
    assert choose_answer(good, bad) is good
    assert choose_answer(good, refuse) is good
    assert choose_answer(good, better) is better
