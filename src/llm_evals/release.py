"""Compare a release candidate against a paired, versioned baseline."""

from llm_evals.scenario import paired_gate

LOWER_BARS = {
    "recall_at_5": (0.05, 0.80),
    "key_fact_coverage": (0.05, 0.65),
    "faithfulness": (0.05, 0.80),
    "citation_validity": (0.03, 0.92),
    "out_of_scope_refusal": (None, 0.75),
}
UPPER_BAR = "superseded_citations"


def compare(reference, candidate):
    if any(
        not reference.get(k) or reference[k] != candidate.get(k)
        for k in ("evaluation", "target_snapshot", "scorer_version")
    ):
        raise ValueError("Baseline and candidate must share cases, target snapshot and scorer version")
    if reference["target_snapshot"] not in {"A", "B"}:
        raise ValueError("Unknown target snapshot")
    older = reference["metrics"]
    newer = candidate["metrics"]
    checks = {}
    bars = dict(LOWER_BARS)
    if candidate["target_snapshot"] == "B":
        bars[UPPER_BAR] = (0.10, 0.80)
    for metric, (tolerance, floor) in bars.items():
        if metric not in older or metric not in newer:
            raise ValueError(f"Required metric missing: {metric}")
        a, b = older[metric], newer[metric]
        if any(
            type(value) not in (int, float) or not 0 <= value <= 1 for value in [*a.values(), *b.values()]
        ):
            raise ValueError(f"Invalid metric values: {metric}")
        if metric == UPPER_BAR:
            a, b = ({k: 1 - v for k, v in side.items()} for side in (a, b))
        result = paired_gate(a, b, tolerance if tolerance is not None else 1.0, floor)
        if metric == UPPER_BAR:
            result["before"], result["after"] = 1 - result["before"], 1 - result["after"]
            result["change"] *= -1
            result["interval95"] = [-v for v in reversed(result["interval95"])]
        checks[metric] = result
    return {"blocked": any(v["blocked"] for v in checks.values()), "checks": checks}
