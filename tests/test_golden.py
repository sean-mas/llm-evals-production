"""Golden-set builder: the automatic checks catch the drafting mistakes they claim to catch."""

import numpy as np

from llm_evals import golden
from llm_evals.chunking import Chunk

PASSAGE = (
    "Place the platform subscriptions under the Platform management group. "
    "Decommissioned subscriptions are kept for 30 to 60 days before deletion."
)


def chunk(text=PASSAGE, path="ready/x.md"):
    return Chunk(id=f"A:{path}#0", text=text, title="T", section="S", url="", path=path, snapshot="A")


def normal(**kw):
    item = {
        "slice": "normal",
        "question": "How long do we keep a cancelled subscription around?",
        "reference_answer": "30 to 60 days.",
        "key_facts": ["30 to 60 days|30-60 days"],
        "source": chunk().to_dict(),
    }
    return {**item, **kw}


def test_good_normal_item_passes():
    assert golden.check(normal()) == []


def test_invented_fact_and_copied_question_are_caught():
    assert "key fact not in passage" in golden.check(normal(key_facts=["90 days"]))
    copied = "Are decommissioned subscriptions kept for 30 to 60 days before deletion?"
    assert "question copies passage" in golden.check(normal(question=copied))


def test_changed_item_must_differ_between_versions():
    old = chunk("Deploy with the caf-enterprise-scale Terraform module for the platform.")
    new = chunk("Deploy with Azure Verified Modules for the platform.", path="ready/y.md")
    item = {
        "slice": "changed",
        "question": "Which Terraform thing should we use to roll out the platform?",
        "key_facts_old": ["caf-enterprise-scale"],
        "key_facts_new": ["Azure Verified Modules"],
        "source": old.to_dict(),
        "source_b": new.to_dict(),
    }
    assert golden.check(item) == []
    same = {**item, "source_b": chunk("Use caf-enterprise-scale or Azure Verified Modules.").to_dict()}
    assert "old key fact also in the new passage" in golden.check(same)
    hint = {**item, "question": "Which Terraform module does the updated guidance recommend?"}
    assert "question hints at the version" in golden.check(hint)


def test_dedupe_drops_near_duplicates():
    items = [{"question": q} for q in ("a", "b", "c")]
    vecs = {"a": np.array([1.0, 0.0]), "b": np.array([0.99, 0.141]), "c": np.array([0.0, 1.0])}
    kept = golden.dedupe(items, lambda qs: [vecs[q] for q in qs])
    assert [i["question"] for i in kept] == ["a", "c"]


def test_passages_spread_over_pages_before_doubling_up():
    long = " ".join(["word"] * 90)
    chunks = [chunk(long, path=f"ready/p{p}.md") for p in range(5) for _ in range(3)]
    picked = golden.pick_passages(chunks, 7, seed=1)
    assert len({c.path for c in picked}) == 5 and len(picked) == 7


def test_parse_json_handles_fences():
    assert golden.parse_json('```json\n{"items": []}\n```') == {"items": []}


def test_paired_power_formula_matches_simulation():
    import random

    from llm_evals import power

    n, drop, churn, rng = 150, 0.10, 0.05, random.Random(0)
    z = 1.6449
    hits = 0
    for _ in range(2000):
        diffs = []
        for _ in range(n):
            u = rng.random()
            diffs.append(-1 if u < drop + churn else (1 if u < drop + 2 * churn else 0))
        mean = sum(diffs) / n
        sd = (sum((d - mean) ** 2 for d in diffs) / (n - 1)) ** 0.5
        hits += (-mean) / (sd / n**0.5) > z
    assert abs(hits / 2000 - power.paired_power(drop, n, churn)) < 0.05


def test_long_key_fact_is_caught():
    item = normal(key_facts=["kept for 30 to 60 days before deletion"])
    assert "key fact too long" in golden.check(item)


def test_checked_slices_are_locked_and_ids_match_owner_verdicts():
    import json

    from llm_evals.config import DATA

    cand = json.loads((DATA / "golden" / "candidates.json").read_text())
    locked = json.loads((DATA / "golden" / "locked.json").read_text())["items"]
    by_id = {i["id"]: i["question"] for i in cand["items"]}
    assert all(by_id[i["id"]] == i["question"] for i in locked)
    checks = json.loads((DATA / "golden" / "human-check.json").read_text())["rounds"]
    assert all(v["id"] in by_id for r in checks for v in r["verdicts"])


def test_reviewed_content_cannot_change_under_same_id():
    import pytest

    items = golden.load_candidates()["items"]
    sample = golden.human_sample(items)
    assert len(sample) == sum(golden.SETTINGS["human_check"].values())
    sample[0]["reference_answer"] = "silently edited"
    with pytest.raises(ValueError, match="Reviewed question"):
        golden.human_sample(items)


def test_candidate_audit_and_review_page_are_current(tmp_path, monkeypatch):
    import json

    from llm_evals import review_page

    cand = golden.load_candidates()
    report = golden.audit(cand)
    assert report == json.loads((golden.ROOT / "reports/golden-audit.json").read_text())
    assert report["selection"]["selected"] == golden.SETTINGS["sizes"]
    assert report["changed_a"]["partial_or_zero"] == report["changed_b"]["partial_or_zero"] == 0
    rows = review_page.sample_items(("changed",))
    assert len({r["id"] for r in rows}) == golden.SETTINGS["sizes"]["changed"]
    assert all(r["source_text"] and r["source_b_text"] for r in rows)
    monkeypatch.setattr(review_page, "OUT", tmp_path / "golden-check.html")
    review_page.write(("changed",))
    assert (tmp_path / "changed-check.html").read_bytes() == (
        golden.ROOT / "reports/review/changed-check.html"
    ).read_bytes()


def test_draft_cannot_overwrite_locked_work():
    import pytest

    with pytest.raises(ValueError, match="locks"):
        golden.draft_all()


def test_complete_owner_review_preserves_selection(tmp_path, monkeypatch):
    import json

    cand = golden.load_candidates()
    rounds = json.loads((golden.GOLDEN / "human-check.json").read_text())["rounds"]
    ids = [v["id"] for r in rounds for v in r["verdicts"]]
    assert sorted(ids) == sorted(set(cand["human_check_ids"]))
    path = tmp_path / "candidates.json"
    path.write_bytes(golden.CANDIDATES.read_bytes())
    monkeypatch.setattr(golden, "CANDIDATES", path)
    assert golden.build(None) == cand["report"]
    assert json.loads(path.read_text()) == cand
