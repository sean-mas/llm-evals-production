import json

import pytest

from llm_evals import golden, metrics, scoring


def test_frozen_inputs_and_scoring_report(tmp_path, monkeypatch):
    scoring.verify()
    report = scoring.report()
    assert report == json.loads((golden.ROOT / "reports/scoring-v1.json").read_text())
    assert not any(report[s]["reference_misses"] for s in "AB")
    lock = tmp_path / "eval.lock"
    lock.write_text("{}")
    monkeypatch.setattr(scoring, "LOCK", lock)
    with pytest.raises(ValueError, match="lock"):
        scoring.verify()


def test_same_paired_ids_and_b_evidence():
    a = {r["id"]: r for r in scoring.cases("A", paired=True)}
    b = {r["id"]: r for r in scoring.cases("B")}
    assert a.keys() == b.keys()
    chunks = {c.id: c for c in golden.chunk_snapshot("B")}
    pages = golden.page_texts(chunks.values())
    for qid, r in b.items():
        if not r["answerable"]:
            continue
        source = r["source"]
        text = pages[source["path"]]
        if source.get("evidence"):
            text = chunks[source["evidence"]].text
        assert all(golden.fact_in(f, text) for f in r["key_facts"]), qid
        if r["slice"] == "changed":
            assert a[qid]["reference_answer"] != r["reference_answer"]
            assert source["chunk"].startswith("B:")
    assert "n-002" not in b and "n-098" in b


def test_overlay_scopes_alternatives_to_individual_facts():
    originals = {i["id"]: i for i in golden.load_candidates()["items"]}
    rules = json.loads(scoring.RULES.read_text())
    for i in scoring.cases():
        if not i["answerable"]:
            continue
        qid = i["id"]
        edits = rules["alternatives"].get(qid, {})
        assert edits.keys() <= set(originals[qid]["key_facts"])
        assert (None in edits.values()) == (qid in rules["omission_reasons"])
        assert metrics.fact_coverage("unknown", i["key_facts"]) == 0
        assert metrics.fact_coverage(originals[qid]["reference_answer"], i["key_facts"]) == 1
