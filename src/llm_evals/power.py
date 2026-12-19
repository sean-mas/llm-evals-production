"""Power check: which drop in a pass rate can a set of n questions reliably detect?

Two uses, two formulas (normal approximation, checked by simulation in tests):

- Launch check (one version against a fixed bar): how wide is the 95% interval around a pass rate?
- Release gate (old vs new version on the same questions, paired): the smallest true drop that the
  paired comparison flags 80% of the time. Paired helps: a question both versions pass or both fail
  adds no noise. What adds noise is churn, questions that flip between runs for no real reason
  (an LLM at temperature 0 is still not fully deterministic). Churn is an assumption until M3 measures
  it from repeated runs of the same version.
"""

import math
from statistics import NormalDist

Z = NormalDist()


def interval_half_width(p: float, n: int, conf: float = 0.95) -> float:
    return Z.inv_cdf(0.5 + conf / 2) * math.sqrt(p * (1 - p) / n)


def paired_power(drop: float, n: int, churn: float, alpha: float = 0.05) -> float:
    """Power of a one-sided paired test: each question gets worse with prob drop+churn, better with churn."""
    worse, better = drop + churn, churn
    var = worse + better - drop**2
    if var <= 0:
        return 1.0
    se = math.sqrt(var / n)
    return Z.cdf(drop / se - Z.inv_cdf(1 - alpha))


def min_detectable_drop(n: int, churn: float, power: float = 0.8, alpha: float = 0.05) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if paired_power(mid, n, churn, alpha) >= power:
            hi = mid
        else:
            lo = mid
    return round(hi, 3)


def table(sizes: dict[str, int], churns=(0.02, 0.05, 0.10), p: float = 0.85) -> list[dict]:
    rows = []
    for name, n in sizes.items():
        row = {"set": name, "n": n, "interval_±": round(interval_half_width(p, n), 3)}
        for c in churns:
            row[f"drop_at_churn_{c}"] = min_detectable_drop(n, c)
        rows.append(row)
    return rows
