"""M3 baseline on snapshot A. Cache ranked evidence independently of generation."""

import json
import random
import subprocess
from statistics import mean

from llm_evals import scoring, system_config
from llm_evals.config import ROOT
from llm_evals.retrieval import Encoders, Index

RUNS = ROOT / "reports/runs"
SEARCH = RUNS / "m3-search.json"


def metadata(cfg):
    return {
        "git": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "snapshot": "A",
        "evaluation": scoring.verify(),
        "config": cfg,
        "fingerprint": system_config.fingerprint(cfg),
    }


def retrieval_row(case, hits, threshold):
    ids = [h.chunk.id for h in hits]
    top = hits[0].rerank_score if hits else None
    row = {
        "id": case["id"],
        "slice": case["slice"],
        "hits": [h.to_trace() for h in hits],
        "weak": not hits or (top is not None and top < threshold),
    }
    if case["answerable"]:
        ranks = [n for n, x in enumerate(ids, 1) if x.split("#")[0] == "A:" + case["source"]["path"]]
        row.update(
            recall=int(bool(ranks)),
            rr=1 / ranks[0] if ranks else 0,
            precision=len(ranks) / len(ids) if ids else 0,
        )
    return row


def summarize(rows):
    ans = [r for r in rows if "recall" in r]
    return {
        "n": len(ans),
        "found": sum(r["recall"] for r in ans),
        "recall_at_5": mean(r["recall"] for r in ans),
        "mrr": mean(r["rr"] for r in ans),
        "page_precision": mean(r["precision"] for r in ans),
        "weak_answerable": sum(r["weak"] for r in ans),
        "weak_out_of_scope": sum(r["weak"] for r in rows if "recall" not in r),
    }


def write(path, run):
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(run, indent=1, ensure_ascii=False) + "\n")
    temp.replace(path)


def search():
    from qdrant_client import QdrantClient

    cfg = system_config.load()
    run = metadata(cfg)
    enc = Encoders.load(cfg["embedder"]["model"], cfg["reranker"]["model"])
    index = Index(cfg, enc, QdrantClient(":memory:"))
    rows = []
    for i, case in enumerate(scoring.cases(), 1):
        hits = index.search(case["question"]).hits
        rows.append(retrieval_row(case, hits, cfg["gate"]["min_score"]))
        if i % 30 == 0:
            print(i, flush=True)
    run.update(rows=rows, summary=summarize(rows))
    write(SEARCH, run)
    return run["summary"]


def label_ids():
    # Sample before seeing any generated answers. Same IDs on retries.
    rng = random.Random(20261219)
    rows = list(scoring.cases())
    ids = []
    for name, n in [("normal", 12), ("changed", 8)]:
        ids += rng.sample(sorted(i["id"] for i in rows if i["slice"] == name), n)
    rng.shuffle(ids)
    return ids


class RecordedIndex:
    """Feed the same ordered chunks to the production assistant without rerunning retrieval."""

    def __init__(self, rows, cases=None):
        from llm_evals.chunking import chunk_snapshot

        self.chunks = {c.id: c for c in chunk_snapshot("A")}
        self.rows = {r["question"]: rows[r["id"]] for r in cases or scoring.cases()}

    def search(self, query):
        from llm_evals.retrieval import Hit, SearchResult

        row = self.rows[query]
        hits = [
            Hit(
                self.chunks[h["id"]],
                keyword_rank=h["keyword_rank"],
                vector_rank=h["vector_rank"],
                rerank_score=h["rerank_score"],
                current=h["current"],
            )
            for h in row["hits"]
        ]
        return SearchResult(hits, len(hits), True)


def answers(full=False):
    import hashlib

    from llm_evals import assistant, golden, metrics

    cfg = system_config.load()
    run = metadata(cfg)
    search_run = json.loads(SEARCH.read_text())
    if any(search_run[k] != run[k] for k in ("config", "evaluation")):
        raise ValueError("Search inputs changed")
    rows = {r["id"]: r for r in search_run["rows"]}
    index = RecordedIndex(rows)
    app = assistant.Assistant(cfg, index)
    cases = {i["id"]: i for i in scoring.cases()}
    raw = {i["id"]: i for i in golden.load_candidates()["items"]}
    run.update(search_sha256=hashlib.sha256(SEARCH.read_bytes()).hexdigest(), rows=[], complete=False)
    ids = list(cases) if full else label_ids()
    path = RUNS / ("m3-launch.json" if full else "m3-label-sample.json")
    if full:
        saved = (
            json.loads(path.read_text())
            if path.exists()
            else json.loads((RUNS / "m3-label-sample.json").read_text())
        )
        keys = ("config", "evaluation", "search_sha256")
        if any(saved[k] != run[k] for k in keys):
            raise ValueError("Saved answers have different evaluation inputs")
        existing = {row["id"]: row for row in saved["rows"]}
        if not existing.keys() <= cases.keys():
            raise ValueError("Saved answers include unexpected questions")
        if path.exists() and saved["complete"]:
            if existing.keys() != cases.keys() or len(existing) != len(saved["rows"]):
                raise ValueError("Completed baseline must cover every locked question exactly once")
            if "summary" not in saved:
                saved["summary"] = launch_metrics(saved["rows"], cases, search_run["summary"])
                write(path, saved)
            return saved["summary"]
        run["rows"] = list(existing.values())
        ids = sorted(ids, key=lambda qid: cases[qid]["answerable"])
    else:
        existing = {}
    total = len(ids)
    for qid in ids:
        if qid in existing:
            continue
        c = cases[qid]
        question = c["question"]
        hits = index.search(question).hits
        prompt = assistant.render_prompt(cfg["prompt"]["version"], question, hits)
        answer = app.ask(question)
        if (answer.reason == "gate: weak evidence") != rows[qid]["weak"]:
            raise ValueError("Rounding changed the evidence gate")
        text = answer.text if answer.status == "answered" else ""
        run["rows"].append(
            {
                "id": qid,
                "prompt_hash": hashlib.sha256(prompt.encode()).hexdigest(),
                "answer": answer.to_dict(),
                "coverage": metrics.fact_coverage(text, c.get("key_facts", [])),
                "raw_coverage": metrics.fact_coverage(text, raw[qid].get("key_facts", [])),
            }
        )
        run["complete"] = len(run["rows"]) == total
        write(path, run)
        print(len(run["rows"]), qid, answer.status, flush=True)

    if full:
        run["complete"] = len(run["rows"]) == total
        run["summary"] = launch_metrics(run["rows"], cases, search_run["summary"])
        write(path, run)
        return run["summary"]


def launch_metrics(rows, cases, search):
    answerable = [r for r in rows if cases[r["id"]]["answerable"]]
    out = [r for r in rows if not cases[r["id"]]["answerable"]]
    claims_attempted = [r["answer"] for r in rows if r["answer"]["status"] != "abstained"]
    return {
        "recall_at_5": search["recall_at_5"],
        "refused_out_of_scope": sum(r["answer"]["status"] == "abstained" for r in out),
        "out_of_scope_n": len(out),
        "citation_validity": (
            mean(
                bool(a["cited"]) and all(1 <= n <= len(a["sources"]) for n in a["cited"])
                for a in claims_attempted
            )
            if claims_attempted
            else None
        ),
        "citation_attempts": len(claims_attempted),
        "coverage": mean(r["coverage"] for r in answerable) if answerable else None,
        "raw_coverage": mean(r["raw_coverage"] for r in answerable) if answerable else None,
        "answerable_n": len(answerable),
    }
