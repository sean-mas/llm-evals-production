import json

import pytest

from llm_evals import faults, release, scenario


def test_fault_detectors_isolate_single_faults_and_controls():
    rows = faults.fixture()
    ref = faults.signals(rows)
    original = json.dumps(rows)
    for name, component in faults.FAULTS.items():
        assert faults.detect(ref, faults.signals(faults.inject(rows, name))) == component
    assert faults.detect(ref, faults.signals(faults.inject(rows, None))) == "control"
    assert json.dumps(rows) == original


def test_release_blocks_regressions_and_stale_citations():
    metrics = {k: {f"case{i}": 1.0 for i in range(12)} for k in release.LOWER_BARS}
    metrics["superseded_citations"] = {f"case{i}": 0.0 for i in range(12)}
    stable = {"evaluation": "frozen", "target_snapshot": "B", "scorer_version": "v2", "metrics": metrics}
    assert not release.compare(stable, stable)["blocked"]
    variant = {
        **stable,
        "metrics": {**metrics, "superseded_citations": dict.fromkeys(metrics["citation_validity"], 0.4)},
    }
    assert release.compare(stable, variant)["checks"]["superseded_citations"]["blocked"]
    with pytest.raises(ValueError, match="share cases"):
        release.compare(stable, {**variant, "scorer_version": "v1"})


def test_paired_gate_requires_comparable_cases():
    with pytest.raises(ValueError, match="matching"):
        scenario.paired_gate({"same": 1, "removed": 1}, {"same": 1})
    result = scenario.paired_gate({"a": 1, "b": 1}, {"a": 0, "b": 0})
    assert result["blocked"] and result["interval95"] == [-1, -1]


def test_fact_response_uses_independent_ids_and_controls():
    from llm_evals import fact_eval

    cases = [{"id": "x", "facts": ["one", "two"]}, {"id": "y", "facts": ["three"]}]
    response = '{"y.1":["M","no third fact"],"x.2":["C","wrong date"],"x.1":["P","first is stated"]}'
    parsed = fact_eval.parse(response, cases)
    assert [code for code, _ in parsed["x"]] == ["P", "C"]
    with pytest.raises(ValueError, match="IDs"):
        fact_eval.parse('{"y.1":["P","only one id"]}', cases)


def test_recorded_semantic_run_uses_same_launch_and_validated_scorer():
    import hashlib

    from llm_evals import baseline, fact_eval

    launch = baseline.RUNS / "m3-launch.json"
    rescore = json.loads(fact_eval.RESULT.read_text())
    validation = json.loads(fact_eval.VALIDATED.read_text())
    assert rescore["launch_sha256"] == hashlib.sha256(launch.read_bytes()).hexdigest()
    assert rescore["validation_sha256"] == hashlib.sha256(fact_eval.VALIDATED.read_bytes()).hexdigest()
    assert rescore["scorer"] == validation["scorer"] == fact_eval.settings()
    assert validation["summary"]["passes"]
    assert {r["id"] for r in rescore["rows"]} == {r["id"] for r in json.loads(launch.read_text())["rows"]}
    for row in rescore["rows"]:
        if row.get("codes"):
            assert row["coverage"] == row["codes"].count("P") / len(row["codes"])
