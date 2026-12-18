"""The assistant's parts, with fake models: no downloads, no API keys, in-memory Qdrant."""

import hashlib

import numpy as np
import pytest
from qdrant_client import QdrantClient

from llm_evals import assistant as asst
from llm_evals import llm, system_config
from llm_evals.chunking import chunk_page, chunk_snapshot
from llm_evals.retrieval import Encoders, Index, tokenize


def fake_embed(texts):
    """Bag of hashed words: similar texts get similar vectors."""
    out = np.zeros((len(texts), 64), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in tokenize(text):
            out[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(norms == 0, 1, norms)


def fake_rerank(query, docs):
    q = set(tokenize(query))
    return [float(len(q & set(tokenize(d)))) for d in docs]


FAKES = Encoders(fake_embed, fake_rerank, "fake-embed", "fake-rerank")


@pytest.fixture(scope="module")
def index():
    return Index(system_config.load(), FAKES, client=QdrantClient(":memory:"))


def test_config_override_is_a_small_diff():
    cfg = system_config.load({"reranker": {"enabled": False}})
    assert cfg["reranker"]["enabled"] is False
    assert cfg["reranker"]["top_n"] == system_config.load()["reranker"]["top_n"]
    assert system_config.fingerprint(cfg) != system_config.fingerprint(system_config.load())


def test_chunks_follow_headings_and_keep_code_blocks():
    body = (
        "# Page\n\nIntro " + "word " * 30 + "\n\n## Deploy\n\n```hcl\n# not a heading\n```\n" + "step " * 30
    )
    chunks = chunk_page({"path": "p.md", "title": "T", "url": "u"}, body, "A", 300, 25)
    assert [c.section for c in chunks] == ["Page", "Page > Deploy"]
    assert "# not a heading" in chunks[1].text


def test_real_corpus_chunks_are_reasonable():
    chunks = chunk_snapshot("A")
    sizes = sorted(len(c.text.split()) for c in chunks)
    assert len(chunks) > 500
    assert sizes[len(sizes) // 2] < 300
    assert len({c.id for c in chunks}) == len(chunks)


def test_hybrid_search_finds_the_terraform_page(index):
    result = index.search("deploy landing zones with the caf-enterprise-scale Terraform module")
    paths = [h.chunk.path for h in result.hits]
    assert "ready/landing-zone/deploy-landing-zones-with-terraform.md" in paths
    assert result.reranked and result.hits[0].keyword_rank is not None


def test_superseded_pages_are_marked():
    cfg = system_config.load({"docs": {"snapshots": ["A", "B"], "current": "B"}})
    idx = Index(cfg, FAKES, client=QdrantClient(":memory:"))
    hits = idx.search("caf-enterprise-scale Terraform module").hits
    assert any(h.chunk.snapshot == "A" and not h.current for h in hits)


@pytest.mark.parametrize(
    ("reply", "status"),
    [
        ("Use management groups [S1].", "answered"),
        ("Use management groups 【S2】.", "answered"),
        ("Use management groups [S1, S3].", "answered"),
        ("Use management groups [S1, S9].", "rejected"),
        ("NOT IN THE DOCS", "abstained"),
        ("Use management groups.", "rejected"),
        ("Use management groups [S9].", "rejected"),
    ],
)
def test_citation_check(reply, status):
    assert asst.check_citations(reply, n_sources=5)[0] == status


def test_ask_end_to_end_with_a_fake_model(index, monkeypatch):
    def fake_complete(name, messages, **_):
        assert "[S1]" in messages[0]["content"]
        return llm.Reply("Use the Terraform module [S1].", name, 100, 10, 0.1, cached=False)

    monkeypatch.setattr(asst.llm, "complete", fake_complete)
    answer = asst.Assistant(index.config, index).ask("How do I deploy with Terraform?")
    assert answer.status == "answered" and answer.cited == [1]
    assert answer.retrieval["gate"]["top_score"] is not None
    assert answer.config == system_config.fingerprint(index.config)


def test_weak_evidence_is_refused_without_calling_the_model(index, monkeypatch):
    monkeypatch.setattr(asst.llm, "complete", lambda *a, **k: pytest.fail("model must not be called"))
    cfg = system_config.deep_merge(index.config, {"gate": {"min_score": 1000}})
    answer = asst.Assistant(cfg, index).ask("What is the capital of France?")
    assert answer.status == "abstained" and answer.reason.startswith("gate")


def test_model_names_need_a_provider():
    assert llm.split_name("groq:openai/gpt-oss-120b") == ("groq", "openai/gpt-oss-120b")
    with pytest.raises(ValueError):
        llm.split_name("gpt-4")


def test_replay_mode_never_calls_an_api(monkeypatch, tmp_path):
    monkeypatch.setenv("EVALS_REPLAY_ONLY", "1")
    monkeypatch.setattr(llm, "CACHE", tmp_path)
    with pytest.raises(RuntimeError, match="replay mode"):
        llm.complete("groq:x", [{"role": "user", "content": "hi"}])


def test_fact_rules_match_whole_words_and_alternatives():
    from llm_evals import metrics

    text = "Use the Corp management group; keep it to 3-4 levels."
    assert metrics.fact_hits(text, ["corp", "three to four|3-4", "online"]) == [True, True, False]
    assert metrics.fact_hits("corporate", ["corp"]) == [False]
    assert metrics.fact_coverage("x", []) is None
    assert metrics.decision_correct("abstained", answerable=False)
    assert not metrics.decision_correct("rejected", answerable=True)


def test_fact_rules_ignore_unicode_hyphens_and_bold():
    from llm_evals import metrics

    text = "An **application‑centric** model and policy–driven governance."
    assert metrics.fact_hits(text, ["application-centric", "policy-driven governance"]) == [True, True]


def test_grouped_citations_are_all_counted():
    assert asst.check_citations("A [S1, S3] and B [S2][S4].", n_sources=5)[2] == [1, 2, 3, 4]


def test_bakeoff_summary_counts_outages_separately():
    from llm_evals.bakeoff import summarize

    ok = {"answerable": True, "status": "answered", "decision_correct": True, "fact_coverage": 1.0}
    rows = [{**ok, "latency_s": 1.0, "cached": False, "tokens": 100}, {"answerable": True, "status": "error"}]
    s = summarize(rows)
    assert s["api_errors"] == 1 and s["completed"] == 1 and s["fact_coverage"] == 1.0
    assert summarize([{"answerable": True, "status": "error"}]) == {"api_errors": 1, "completed": 0}


def test_backup_answers_only_when_primary_quota_is_out(monkeypatch):
    from llm_evals import llm

    calls = []

    def fake_complete(name, messages, **kw):
        calls.append(name)
        if name == "groq:primary":
            raise llm.QuotaExhausted("out")
        return llm.Reply("ok [S1]", "m", 1, 1, 0.1, False, served_by=name)

    monkeypatch.setattr(llm, "complete", fake_complete)
    gen = {"model": "groq:primary", "backup": ["cloudflare:backup"], "temperature": 0, "max_tokens": 10}
    assert asst.generate(gen, "p").served_by == "cloudflare:backup"
    assert calls == ["groq:primary", "cloudflare:backup"]
    with pytest.raises(llm.QuotaExhausted):
        asst.generate({**gen, "backup": []}, "p")


def test_system_config_names_generator_backup_and_a_different_family_judge():
    import yaml

    from llm_evals import system_config
    from llm_evals.config import ROOT

    gen = system_config.load()["generator"]
    judge = yaml.safe_load((ROOT / "config" / "evals.yaml").read_text())["judge"]["model"]
    assert gen["model"].endswith("gpt-oss-120b") and all(b.endswith("gpt-oss-120b") for b in gen["backup"])
    assert "gpt-oss" not in judge
