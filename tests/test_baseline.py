import json
from types import SimpleNamespace

from llm_evals import baseline, scoring
from llm_evals.retrieval import Hit


def test_retrieval_credits_expected_snapshot_and_separates_gate():
    def hit(snapshot, n):
        return Hit(
            SimpleNamespace(id=f"{snapshot}:ready/x.md#{n}", snapshot=snapshot, title="x", section="s"),
            rerank_score=-1,
        )

    c = {"id": "example", "slice": "normal", "answerable": True, "source": {"path": "ready/x.md"}}
    row = baseline.retrieval_row(c, [hit("B", 0), hit("A", 1), hit("A", 2)], 0)
    assert row["recall"] == 1 and row["rr"] == 0.5 and row["precision"] == 2 / 3
    assert row["weak"]
    empty = baseline.retrieval_row(c, [], 0)
    assert empty["weak"] and empty["recall"] == 0
    refusal = baseline.retrieval_row(dict(c, answerable=False), [], 0)
    assert "recall" not in refusal
    summary = baseline.summarize([row, empty, refusal])
    assert summary["n"] == 2 and summary["recall_at_5"] == 0.5 and summary["weak_out_of_scope"] == 1


def test_search_replay_and_report():
    run = json.loads(baseline.SEARCH.read_text())
    assert run["evaluation"] == scoring.verify()
    assert baseline.summarize(run["rows"]) == run["summary"]
    rows = {r["id"]: r for r in run["rows"]}
    index = baseline.RecordedIndex(rows)
    cases = list(scoring.cases())
    assert len(cases) == len(rows) == len(run["rows"])
    for c in cases:
        hits = index.search(c["question"]).hits
        assert baseline.retrieval_row(c, hits, run["config"]["gate"]["min_score"]) == rows[c["id"]]


def test_label_set_preselected():
    ids = baseline.label_ids()
    assert len(set(ids)) == len(ids) == 20
    assert sum(qid.startswith("c-") for qid in ids) == 8


def test_grader_rejects_missing_support_and_incomplete_labels():
    import pytest

    from llm_evals import grader

    with pytest.raises(ValueError):
        grader.parse('{"verdict":"pass","reason":"ok","claims":[]}')
    owner = [{"id": str(n), "verdict": "pass" if n % 2 else "fail"} for n in range(20)]
    ids = [r["id"] for r in owner]
    judge = [dict(r) for r in owner]
    for n in (0, 2, 4):
        judge[n]["verdict"] = "pass"
    result = grader.agreement(judge, owner, ids)
    assert result["agreement"] == 0.85 and result["false_passes"] == 3 and not result["passes_gate"]
    with pytest.raises(ValueError):
        grader.agreement(judge, owner[:-1], ids)


def test_grade_without_revealing_human_labels(tmp_path, monkeypatch):
    from llm_evals import answer_review, grader, llm

    ids = baseline.label_ids()
    labels = [
        {"id": qid, "verdict": "fail" if i else "pass", "note": "owner-only"} for i, qid in enumerate(ids)
    ]

    def fake(model, messages, **kwargs):
        assert "owner-only" not in str(messages)
        assert "verdict" not in messages[-1]["content"]
        return SimpleNamespace(model=model, text='{"verdict":"fail","reason":"missing detail","claims":[]}')

    monkeypatch.setattr(llm, "complete", fake)
    monkeypatch.setattr(baseline, "RUNS", tmp_path)
    monkeypatch.setattr(
        answer_review,
        "examples",
        lambda: (
            {
                "id": qid,
                "question": "q",
                "answer": "a",
                "status": "answered",
                "reference": "reference",
                "citations": {},
            }
            for qid in ids
        ),
    )
    result = grader.validate(labels)
    assert result["false_fails"] == 1


def test_review_artifact_is_complete_and_blind(tmp_path):
    import hashlib

    from llm_evals import answer_review

    sample = json.loads(answer_review.SAMPLE.read_text())
    assert sample["search_sha256"] == hashlib.sha256(baseline.SEARCH.read_bytes()).hexdigest()
    path = tmp_path / "answers.html"
    answer_review.write(path)
    assert path.read_bytes() == answer_review.OUT.read_bytes()
    html = path.read_text()
    assert html.count("<article data-id=") == len(baseline.label_ids())
    assert "raw_coverage" not in html and "judge_score" not in html


def test_launch_metrics_include_rejected_citations_and_answerable_refusals():
    rows = [
        {"id": "a", "coverage": 0.0, "raw_coverage": 0.0, "answer": {"status": "abstained"}},
        {
            "id": "b",
            "coverage": 1.0,
            "raw_coverage": 0.5,
            "answer": {"status": "answered", "cited": [1], "sources": [{}]},
        },
        {"id": "c", "coverage": None, "raw_coverage": None, "answer": {"status": "abstained"}},
        {
            "id": "d",
            "coverage": None,
            "raw_coverage": None,
            "answer": {"status": "rejected", "cited": [2], "sources": [{}]},
        },
    ]
    cases = {row["id"]: {"answerable": row["id"] in {"a", "b"}} for row in rows}
    result = baseline.launch_metrics(rows, cases, {"recall_at_5": 0.94})
    assert result["coverage"] == 0.5
    assert result["raw_coverage"] == 0.25
    assert result["citation_validity"] == 0.5
    assert result["citation_attempts"] == 2
    assert result["refused_out_of_scope"] == 1 and result["out_of_scope_n"] == 2


def test_launch_decision_can_prove_failure_from_incomplete_run():
    from llm_evals import launch_report

    cases = [{"id": str(i), "answerable": i < 10} for i in range(12)]
    rows = [
        {
            "id": str(i),
            "coverage": 0 if i < 10 else None,
            "raw_coverage": 0 if i < 10 else None,
            "answer": {"status": "abstained", "generator": None},
        }
        for i in (0, 1, 2, 10, 11)
    ]
    search = {"summary": {"recall_at_5": 0.94}, "rows": [{"id": "3", "weak": True}]}
    calibration = {"agreement": 0.9, "false_passes": 0, "passes_gate": True}
    result = launch_report.decision({"rows": rows, "complete": False}, cases, search, calibration)
    assert result["decision"] == "blocked"
    assert result["checks"]["coverage"] == {"value": None, "bar": 0.7, "status": "fail", "upper_bound": 0.6}
    assert result["checks"]["citation_validity"]["status"] == "pending"
    assert result["checks"]["refusal"]["value"] == 1
