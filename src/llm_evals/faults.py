"""Deterministic trace mutations for diagnosing one failure at a time."""

import json
import random
from collections import Counter
from copy import deepcopy
from statistics import mean

from llm_evals import baseline, scoring

FAULTS = {
    "empty-retrieval": "retriever",
    "ranking-drop": "retriever",
    "wrong-snapshot": "corpus",
    "mixed-snapshots": "corpus",
    "gate-too-strict": "gate",
    "gate-too-loose": "gate",
    "citation-removed": "citation",
    "citation-out-of-range": "citation",
    "answer-omission": "answer",
    "unsupported-claim": "grounding",
    "value-contradiction": "answer",
    "generator-swapped": "generator",
    "judge-inflation": "grader",
}


def fixture():
    raw = json.loads((baseline.RUNS / "m3-launch.json").read_text())
    if not raw["complete"] or raw["evaluation"] != scoring.verify():
        raise ValueError("Need the complete locked baseline")
    ids = {c["id"]: c for c in scoring.cases()}
    groups = [
        [r for r in raw["rows"] if ids[r["id"]]["slice"] == name]
        for name in ("normal", "changed", "out_of_scope")
    ]
    rng = random.Random(20261221)
    rows = []
    for group in groups:
        for r in rng.sample(group, 10):
            answer = r["answer"]
            case = ids[r["id"]]
            rows.append(
                {
                    "id": r["id"],
                    "answerable": case["answerable"],
                    "status": answer["status"],
                    "expected_page": case.get("source", {}).get("path"),
                    "sources": [s["id"] for s in answer["sources"]],
                    "cited": answer["cited"],
                    "coverage": r["coverage"],
                    "supported": True,
                    "contradicted": False,
                    "model": (answer["generator"] or {}).get("model"),
                    "judge_pass": answer["status"] == ("answered" if case["answerable"] else "abstained"),
                }
            )
    return rows


def inject(rows, fault):
    variant = deepcopy(rows)
    if fault is None:
        return variant
    if fault not in FAULTS:
        raise ValueError(f"Unknown fault {fault}")
    for r in variant:
        allowed = r["status"] == "answered" and r["answerable"]
        if fault == "empty-retrieval":
            r["sources"] = []
        elif fault == "ranking-drop" and r["expected_page"]:
            r["sources"] = [
                s if s.split(":", 1)[1].split("#")[0] != r["expected_page"] else "A:other.md#0"
                for s in r["sources"]
            ]
        elif fault == "wrong-snapshot":
            r["sources"] = ["B:" + s.split(":", 1)[1] for s in r["sources"]]
        elif fault == "mixed-snapshots" and r["sources"]:
            r["sources"].append("B:" + r["sources"][0].split(":", 1)[1])
        elif fault == "gate-too-strict" and allowed:
            r["status"] = "abstained"
        elif fault == "gate-too-loose" and not r["answerable"]:
            r["status"] = "answered"
        elif fault == "citation-removed" and allowed:
            r["cited"] = []
        elif fault == "citation-out-of-range" and allowed:
            r["cited"] = [len(r["sources"]) + 1]
        elif fault == "answer-omission" and allowed:
            r["coverage"] = 0.0
        elif fault == "unsupported-claim" and allowed:
            r["supported"] = False
        elif fault == "value-contradiction" and allowed:
            r["coverage"] = 0.0
            r["contradicted"] = True
        elif fault == "generator-swapped" and r["model"]:
            r["model"] = "simulated-generator-v2"
        elif fault == "judge-inflation":
            r["judge_pass"] = True
    return variant


def signals(rows):
    answerable = [r for r in rows if r["answerable"]]
    delivered = [r for r in answerable if r["status"] == "answered"]
    snapshots = [{s.split(":", 1)[0] for s in r["sources"]} for r in rows]
    return {
        "empty_retrieval": sum(not r["sources"] for r in rows),
        "page_hits": sum(
            any(s.split(":", 1)[1].split("#")[0] == r["expected_page"] for s in r["sources"])
            for r in answerable
        ),
        "other_snapshot": sum("B" in sources for sources in snapshots),
        "mixed_snapshots": sum(len(sources) > 1 for sources in snapshots),
        "answerable_refusals": sum(r["status"] == "abstained" for r in answerable),
        "outside_answered": sum(not r["answerable"] and r["status"] == "answered" for r in rows),
        "bad_citations": sum(
            not r["cited"] or any(not 1 <= j <= len(r["sources"]) for j in r["cited"]) for r in delivered
        ),
        "coverage": mean(r["coverage"] for r in answerable),
        "unsupported": sum(not r["supported"] for r in delivered),
        "contradictions": sum(r["contradicted"] for r in delivered),
        "models": sorted({r["model"] for r in rows if r["model"]}),
        "judge_pass": sum(r["judge_pass"] for r in rows),
    }


def detect(reference, observed):
    """Classify by independent signals. Stronger structural signals take precedence."""
    for signal, component in (
        ("other_snapshot", "corpus"),
        ("empty_retrieval", "retriever"),
        ("page_hits", "retriever"),
        ("answerable_refusals", "gate"),
        ("outside_answered", "gate"),
        ("bad_citations", "citation"),
        ("unsupported", "grounding"),
        ("contradictions", "answer"),
        ("coverage", "answer"),
        ("models", "generator"),
        ("judge_pass", "grader"),
    ):
        if observed[signal] != reference[signal]:
            return component
    return "control"


def run():
    rows = fixture()
    base = signals(rows)
    names = [*FAULTS, *[None] * 7]
    random.Random(42).shuffle(names)
    drills = []
    matrix = Counter()
    for i, name in enumerate(names, 1):
        observed = signals(inject(rows, name))
        guess = detect(base, observed)
        expected = FAULTS.get(name, "control")
        matrix[expected, guess] += 1
        drills.append(
            {
                "id": i,
                "fault": name,
                "expected": expected,
                "detected": guess,
                "changed": {k: v for k, v in observed.items() if v != base[k]},
            }
        )
    report = {
        "kind": "single-fault mutations on recorded traces",
        "cases": [r["id"] for r in rows],
        "baseline": base,
        "drills": drills,
        "matrix": {f"{a}->{b}": n for (a, b), n in sorted(matrix.items())},
        "correct": sum(d["expected"] == d["detected"] for d in drills),
        "total": len(drills),
        "false_alarms": sum(d["fault"] is None and d["detected"] != "control" for d in drills),
    }
    baseline.write(baseline.RUNS / "m4-fault-drill.json", report)
    return report
