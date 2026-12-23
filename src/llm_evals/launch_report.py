"""Report the pre-registered M3 launch decision and progress from checkpointed runs."""

import hashlib
import json
from collections import Counter
from math import fsum

from llm_evals import answer_review, baseline, grader, scoring
from llm_evals.config import DATA, ROOT


def decision(launch, cases, search, calibration, faithfulness=None):
    if len({r["id"] for r in launch["rows"]}) != len(launch["rows"]):
        raise ValueError("Duplicate baseline rows")
    ids = {c["id"]: c for c in cases}
    if launch["complete"] and {r["id"] for r in launch["rows"]} != ids.keys():
        raise ValueError("A completed launch must contain every evaluation question")
    counts = Counter(c["answerable"] for c in cases)
    rows = launch["rows"]
    answerable = [r for r in rows if ids[r["id"]]["answerable"]]
    seen_search = {r["id"]: r for r in search["rows"]}
    answered_ids = {r["id"] for r in answerable}
    known_stops = sum(
        r["weak"] and qid not in answered_ids and c["answerable"]
        for qid, c in ids.items()
        if (r := seen_search.get(qid))
    )
    coverage_sum = fsum(r["coverage"] for r in answerable)
    remaining = counts[True] - len(answerable)
    coverage_upper = (coverage_sum + remaining - known_stops) / counts[True]
    stats = baseline.launch_metrics(rows, ids, search["summary"])
    checks = {}

    def check(name, value, bar):
        checks[name] = {
            "value": value,
            "bar": bar,
            "status": "pending" if value is None else "pass" if value >= bar else "fail",
        }

    check("recall_at_5", stats["recall_at_5"], 0.85)
    check(
        "refusal",
        stats["refused_out_of_scope"] / counts[False] if stats["out_of_scope_n"] == counts[False] else None,
        0.80,
    )
    check("citation_validity", stats["citation_validity"] if launch["complete"] else None, 0.95)
    check("coverage", stats["coverage"] if launch["complete"] else None, 0.70)
    checks["coverage"]["upper_bound"] = coverage_upper
    if coverage_upper < 0.70:
        checks["coverage"]["status"] = "fail"
    check("faithfulness", (faithfulness or {}).get("faithfulness"), 0.85)
    check("judge_agreement", calibration["agreement"], 0.80)
    checks["judge_agreement"].update(false_passes=calibration["false_passes"], false_pass_limit=2)
    if not calibration["passes_gate"]:
        checks["judge_agreement"]["status"] = "fail"
    statuses = {v["status"] for v in checks.values()}
    return {
        "decision": "blocked" if "fail" in statuses else "pending" if "pending" in statuses else "pass",
        "completed": len(rows),
        "total": len(cases),
        "checks": checks,
        "observed": stats,
        "answerable_statuses": dict(Counter(r["answer"]["status"] for r in answerable)),
        "served_by": dict(
            Counter((r["answer"]["generator"] or {}).get("served_by") or "local_gate" for r in rows)
        ),
    }


def report():
    path = baseline.RUNS / "m3-launch.json"
    launch_bytes = path.read_bytes()
    launch = json.loads(launch_bytes)
    search = json.loads(baseline.SEARCH.read_text())
    if (
        launch["evaluation"] != scoring.verify()
        or launch["search_sha256"] != hashlib.sha256(baseline.SEARCH.read_bytes()).hexdigest()
    ):
        raise ValueError("Launch and search provenance must match")
    judge = json.loads((baseline.RUNS / "m3-judge.json").read_text())
    examples = list(answer_review.examples())
    if (
        judge["examples_sha256"] != hashlib.sha256(json.dumps(examples, sort_keys=True).encode()).hexdigest()
        or judge["rubric_sha256"] != hashlib.sha256((ROOT / "prompts/judge_v1.md").read_bytes()).hexdigest()
    ):
        raise ValueError("Calibration judgments belong to a different sample or rubric")
    labels = json.loads((DATA / "golden/m3-owner-labels.json").read_text())
    calibration = grader.agreement(judge["rows"], labels, baseline.label_ids())
    faith_path = baseline.RUNS / "m3-launch-judge.json"
    faith = json.loads(faith_path.read_text()) if faith_path.exists() else {}
    if faith and faith["launch_sha256"] != hashlib.sha256(launch_bytes).hexdigest():
        raise ValueError("Claim-support scores belong to a different launch run")
    result = decision(launch, list(scoring.cases()), search, calibration, faith.get("summary"))
    if faith:
        claim_rows = faith["rows"]
        claims = [claim for row in claim_rows for claim in row["claims"]]
        result["claim_progress"] = {
            "answers_scored": len(claim_rows),
            "answers_to_score": result["answerable_statuses"]["answered"],
            "claims_seen": len(claims),
            "supported_claims_seen": sum(claim["supported"] for claim in claims),
            "format_retries": sum(row.get("format_retry", False) for row in claim_rows),
        }
    baseline.write(baseline.RUNS / "m3-launch-decision.json", result)
    return result
