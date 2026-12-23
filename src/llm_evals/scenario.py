"""Six replayable weeks from pinned measurements, with each evidence type recorded."""

import json
import random
from collections import Counter
from statistics import mean

from llm_evals import baseline, scoring, system_config

OUT = baseline.RUNS / "m5-scenario.json"
SEARCH = baseline.RUNS / "m5-search.json"
KNOWLEDGE_FACTS = baseline.RUNS / "m5-knowledge-facts.json"


def read(name):
    return json.loads((baseline.RUNS / f"{name}.json").read_text())


def search(knowledge_only=False):
    from qdrant_client import QdrantClient

    from llm_evals.retrieval import Encoders, Index

    base = system_config.load()
    cf = lambda snapshots, current: {"docs": {"snapshots": snapshots, "current": current}}
    scenarios = {
        "w2_mixed": cf(["A", "B"], "B"),
        "w2_current_only": cf(["B"], "B"),
        "w3_candidate": {"chunking": {"max_words": 200}, "reranker": {"enabled": False}},
    }
    enc = Encoders.load(base["embedder"]["model"], base["reranker"]["model"])
    run = {"evaluation": scoring.verify(), "variants": {}}
    if knowledge_only and SEARCH.exists():
        old = json.loads(SEARCH.read_text())
        if old["evaluation"] == run["evaluation"]:
            run["variants"].update(old["variants"])
    for name, override in scenarios.items():
        if knowledge_only and not name.startswith("w2"):
            continue
        cfg = system_config.deep_merge(base, override)
        current = cfg["docs"]["current"]
        cases = [
            c
            for c in scoring.cases(current)
            if c["answerable"] and (current == "A" or c["slice"] == "changed")
        ]
        index = Index(cfg, enc, QdrantClient(":memory:"))
        rows = []
        for c in cases:
            hits = index.search(c["question"]).hits
            expected = current + ":" + c["source"]["path"]
            rows.append(
                {
                    "id": c["id"],
                    "hit": any(h.chunk.id.split("#")[0] == expected for h in hits),
                    "superseded": any(not h.current for h in hits),
                    "sources": [h.chunk.id for h in hits],
                    "scores": [h.rerank_score for h in hits],
                }
            )
        run["variants"][name] = {
            "override": override,
            "rows": rows,
            "fingerprint": system_config.fingerprint(cfg),
        }
        baseline.write(SEARCH, run)
        print(name, len(rows), flush=True)


def traffic(rows, outside_share, seed):
    rng = random.Random(seed)
    n = 120
    outside = [r for r in rows if r["slice"] == "out_of_scope"]
    inside = [r for r in rows if r["slice"] != "out_of_scope"]
    out_n = round(n * outside_share)
    selected = rng.choices(inside, k=n - out_n) + rng.choices(outside, k=out_n)
    rng.shuffle(selected)
    return [
        {
            "slice": r["slice"],
            "refused": int(r["answer"]["status"] == "abstained"),
            "top_score": r["answer"]["retrieval"]["gate"]["top_score"],
            "case_id": r["id"],
        }
        for r in selected
    ]


def paired_gate(base, candidate, tolerance=0.05, floor=0.80):
    if base.keys() != candidate.keys() or not base:
        raise ValueError("Need matching case IDs for paired scoring")
    deltas = [candidate[k] - base[k] for k in sorted(base)]
    rng = random.Random(42)
    trials = sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(2000))
    lo, hi = trials[50], trials[1949]
    observed = mean(deltas)
    after = mean(candidate.values())
    return {
        "n": len(deltas),
        "before": mean(base.values()),
        "after": after,
        "change": observed,
        "interval95": [lo, hi],
        "blocked": after < floor or (observed < -tolerance - 1e-12 and hi < 0),
    }


def knowledge_facts():
    """Rescore the saved W2 answers by meaning with the frozen, validated launch scorer."""
    from llm_evals import fact_eval

    validation = read("fact-v2-validation")
    if validation["scorer"] != fact_eval.settings() or not validation["summary"]["passes"]:
        raise ValueError("Validate this exact scorer before applying it to the W2 answers")
    recorded = read("m5-knowledge-answers")
    if recorded["evaluation"] != scoring.verify() or "summary" not in recorded:
        raise ValueError("Need the complete recorded W2 answers")
    cases = {c["id"]: c for c in scoring.cases("B") if c["slice"] == "changed"}
    result = {
        "evaluation": recorded["evaluation"],
        "scorer": validation["scorer"],
        "answers_sha256": fact_eval.sha(baseline.RUNS / "m5-knowledge-answers.json"),
        "rows": [],
    }
    for variant in ("w2_mixed", "w2_current_only"):
        rows = [r for r in recorded["rows"] if r["variant"] == variant]
        delivered = [
            {
                "id": r["id"],
                "question": cases[r["id"]]["question"],
                "reference": cases[r["id"]]["reference_answer"],
                "answer": r["answer"]["text"],
                "facts": cases[r["id"]]["key_facts"],
            }
            for r in rows
            if r["answer"]["status"] == "answered"
        ]
        graded = {}
        for g in fact_eval.evaluate(delivered, result["scorer"]["model"]):
            graded[g["id"]] = g
            print(variant, g["id"], g["codes"], flush=True)
        for r in rows:
            facts = cases[r["id"]]["key_facts"]
            g = graded.get(r["id"], {"codes": "M" * len(facts), "reasons": []})
            result["rows"].append(
                {
                    "id": r["id"],
                    "variant": variant,
                    "status": r["answer"]["status"],
                    "codes": g["codes"],
                    "coverage": g["codes"].count("P") / len(facts),
                    "phrase_coverage": r["coverage"],
                    "reasons": g["reasons"],
                }
            )
    baseline.write(KNOWLEDGE_FACTS, result)
    return knowledge_fact_comparison(result)


def knowledge_fact_comparison(facts):
    """Recompute the paired W2 comparison from per-fact codes, after checking what was graded."""
    from llm_evals import fact_eval

    answers = baseline.RUNS / "m5-knowledge-answers.json"
    if (
        facts["evaluation"] != scoring.verify()
        or facts["answers_sha256"] != fact_eval.sha(answers)
        or facts["scorer"] != fact_eval.settings()
    ):
        raise ValueError("W2 fact grades must match the recorded answers and the validated scorer")
    sizes = {c["id"]: len(c["key_facts"]) for c in scoring.cases("B") if c["slice"] == "changed"}
    sides = {}
    for variant in ("w2_mixed", "w2_current_only"):
        rows = {r["id"]: r for r in facts["rows"] if r["variant"] == variant}
        if rows.keys() != sizes.keys() or any(len(rows[k]["codes"]) != n for k, n in sizes.items()):
            raise ValueError("W2 fact grades must cover every changed question")
        sides[variant] = {k: r["codes"].count("P") / len(r["codes"]) for k, r in rows.items()}
    return paired_gate(sides["w2_mixed"], sides["w2_current_only"], floor=0.65)


def run():
    launch = read("m3-launch")
    if launch["evaluation"] != scoring.verify() or not launch["complete"]:
        raise ValueError("Need the finished launch baseline")
    by_id = {c["id"]: c for c in scoring.cases()}
    rows = [{**r, "slice": by_id[r["id"]]["slice"]} for r in launch["rows"]]
    w0, w1 = traffic(rows, 0.15, 42), traffic(rows, 0.55, 43)
    draw = lambda sample: {
        "n": len(sample),
        "refusal": mean(r["refused"] for r in sample),
        "mean_top_score": mean(r["top_score"] for r in sample if r["top_score"] is not None),
        "composition": dict(Counter(r["slice"] for r in sample)),
    }
    cheaper = read("bakeoff-groq_openai_gpt-oss-20b")
    strong = read("bakeoff-groq_openai_gpt-oss-120b")
    common = {r["id"] for r in cheaper["rows"] if r["answerable"] and r["status"] != "error"} & {
        r["id"] for r in strong["rows"] if r["answerable"] and r["status"] != "error"
    }
    points = lambda row: {r["id"]: r["fact_coverage"] for r in row["rows"] if r["id"] in common}
    weeks = {
        "W0": {"evidence": "full recorded launch baseline", "metrics": launch["summary"]},
        "W1": {
            "evidence": "traffic mix replay, same pinned answers",
            "reference": draw(w0),
            "traffic_shift": draw(w1),
        },
        "W4": {
            "evidence": "recorded dev model bake-off, phrase coverage on shared answerable cases",
            "coverage": paired_gate(points(strong), points(cheaper), floor=0.65),
        },
        "W5": {
            "evidence": "injected grader calibration regression on the same 20 owner answers",
            "real_judge": read("m3-judge")["summary"],
            "injected_all_pass": always_pass(),
        },
    }
    swap_path = baseline.RUNS / "m5-judge-swap.json"
    if swap_path.exists():
        swap = json.loads(swap_path.read_text())
        if swap.get("summary"):
            original = {r["id"]: r["verdict"] for r in read("m3-judge")["rows"]}
            candidate = {r["id"]: r["verdict"] for r in swap["rows"]}
            if original.keys() != candidate.keys():
                raise ValueError("Judge swap used different answer IDs")
            weeks["W5"].update(
                evidence="real grader swap on identical owner-labeled answers, plus all-pass control",
                swapped_judge=swap["summary"],
                swapped_model=swap["judge"]["model"],
                real_pass_rate=mean(r["verdict"] == "pass" for r in read("m3-judge")["rows"]),
                swap_pass_rate=mean(r["verdict"] == "pass" for r in swap["rows"]),
                changed_verdicts=sorted(k for k in original if original[k] != candidate[k]),
            )
    if SEARCH.exists():
        search_run = json.loads(SEARCH.read_text())
        if search_run["evaluation"] != launch["evaluation"]:
            raise ValueError("Scenario search uses different evaluation inputs")
        v = search_run["variants"]
        if {"w2_mixed", "w2_current_only"} <= v.keys():
            weeks["W2"] = {
                "evidence": "real retrieval with pinned B targets; citation effects unmeasured",
                **{key: retrieval_stats(v[key]["rows"]) for key in ("w2_mixed", "w2_current_only")},
            }
        if "w3_candidate" in v:
            reference = {r["id"]: r["recall"] for r in read("m3-search")["rows"] if "recall" in r}
            candidate = {r["id"]: r["hit"] for r in v["w3_candidate"]["rows"]}
            weeks["W3"] = {
                "evidence": "real retrieval, candidate reranker disabled and smaller chunks",
                "recall_gate": paired_gate(reference, candidate),
            }
    knowledge_path = baseline.RUNS / "m5-knowledge-answers.json"
    if "W2" in weeks and knowledge_path.exists():
        recorded = json.loads(knowledge_path.read_text())
        if recorded.get("summary"):
            if recorded["evaluation"] != launch["evaluation"]:
                raise ValueError("Recorded W2 answers use different evaluation inputs")
            coverage = {
                name: {r["id"]: r["coverage"] for r in recorded["rows"] if r["variant"] == name}
                for name in ("w2_mixed", "w2_current_only")
            }
            weeks["W2"].update(
                answer_comparison=recorded["summary"],
                coverage_comparison=paired_gate(
                    coverage["w2_mixed"], coverage["w2_current_only"], floor=0.65
                ),
                evidence="paired real retrieval and generation on the changed-document slice",
            )
            if KNOWLEDGE_FACTS.exists():
                weeks["W2"]["semantic_comparison"] = knowledge_fact_comparison(
                    json.loads(KNOWLEDGE_FACTS.read_text())
                )
    report = {
        "kind": "production scenario replay",
        "evaluation": launch["evaluation"],
        "weeks": dict(sorted(weeks.items())),
        "traffic": {"W0": w0, "W1": w1},
    }
    baseline.write(OUT, report)
    return report


def retrieval_stats(rows):
    return {
        "n": len(rows),
        "recall_at_5": mean(r["hit"] for r in rows),
        "superseded_context_rate": mean(r["superseded"] for r in rows),
    }


def always_pass():
    from llm_evals import grader

    labels = json.loads((scoring.golden.GOLDEN / "m3-owner-labels.json").read_text())
    simulated = [{"id": r["id"], "verdict": "pass"} for r in labels]
    return grader.agreement(simulated, labels, baseline.label_ids())


def export_traces(report):
    from llm_evals.tracing import Tracer

    tracer = Tracer()
    if not tracer.enabled:
        raise RuntimeError("Local Langfuse is unavailable")
    for week, summary in report["weeks"].items():
        with tracer.observe(
            "incident-summary",
            input={"week": week},
            metadata={"mode": "recorded-scenario-replay"},
        ) as event:
            event.update(output=summary)
    for week, rows in report["traffic"].items():
        for i, row in enumerate(rows, 1):
            with tracer.observe(
                "traffic-replay",
                input={"week": week, "event": i, "case": row["case_id"]},
                metadata={"mode": "recorded-traffic-replay"},
            ) as event:
                event.update(output={"refused": row["refused"], "top_score": row["top_score"]})
    tracer.flush()


def evidently_report(report):
    from evidently import Report
    from evidently.presets import DataDriftPreset
    from pandas import DataFrame

    columns = ["slice", "refused", "top_score"]
    reference = DataFrame(report["traffic"]["W0"])[columns]
    current = DataFrame(report["traffic"]["W1"])[columns]
    result = Report([DataDriftPreset()]).run(current, reference)
    page = baseline.RUNS.parent / "traffic-drift.html"
    result.save_html(str(page))
    data = baseline.RUNS / "m5-evidently.json"
    baseline.write(data, result.dict())
    return page


def judge_swap():
    from llm_evals import golden, grader

    labels = json.loads((golden.GOLDEN / "m3-owner-labels.json").read_text())
    return grader.validate(
        labels, model="groq:openai/gpt-oss-20b", output=baseline.RUNS / "m5-judge-swap.json"
    )


def knowledge_answers():
    """Generate over each recorded W2 index using the exact evidence order and gate values."""
    from llm_evals import assistant, metrics
    from llm_evals.chunking import chunk_snapshot
    from llm_evals.retrieval import Hit, SearchResult

    search_run = json.loads(SEARCH.read_text())
    if search_run["evaluation"] != scoring.verify():
        raise ValueError("Recorded W2 search inputs changed")
    cases = {c["id"]: c for c in scoring.cases("B") if c["slice"] == "changed"}
    chunks = {c.id: c for snapshot in ("A", "B") for c in chunk_snapshot(snapshot)}
    out = baseline.RUNS / "m5-knowledge-answers.json"
    run = {"evaluation": search_run["evaluation"], "rows": []}
    for name in ("w2_mixed", "w2_current_only"):
        variant = search_run["variants"][name]
        cfg = system_config.load(variant["override"])
        if system_config.fingerprint(cfg) != variant["fingerprint"]:
            raise ValueError("Recorded W2 config changed")
        evidence = {}
        for r in variant["rows"]:
            hits = [
                Hit(chunks[source], rerank_score=score, current=source.startswith("B:"))
                for source, score in zip(r["sources"], r["scores"], strict=True)
            ]
            evidence[cases[r["id"]]["question"]] = SearchResult(hits, len(hits), True)
        from types import SimpleNamespace

        app = assistant.Assistant(cfg, SimpleNamespace(search=evidence.__getitem__))
        for qid, c in cases.items():
            answer = app.ask(c["question"])
            text = answer.text if answer.status == "answered" else ""
            run["rows"].append(
                {
                    "id": qid,
                    "variant": name,
                    "answer": answer.to_dict(),
                    "coverage": metrics.fact_coverage(text, c["key_facts"]),
                    "superseded_citation": any(
                        not answer.sources[n - 1]["current"]
                        for n in answer.cited
                        if 1 <= n <= len(answer.sources)
                    ),
                }
            )
            baseline.write(out, run)
            print(name, qid, flush=True)
    run["summary"] = {}
    for name in ("w2_mixed", "w2_current_only"):
        subset = [r for r in run["rows"] if r["variant"] == name]
        run["summary"][name] = {
            "n": len(subset),
            "phrase_coverage": mean(r["coverage"] for r in subset),
            "superseded_citation_rate": mean(r["superseded_citation"] for r in subset),
            "answered": sum(r["answer"]["status"] == "answered" for r in subset),
        }
    baseline.write(out, run)
    return run["summary"]
