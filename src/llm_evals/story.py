"""The portfolio story, computed from recorded runs: headline chart, grader trust, predictions, README block."""

from collections import Counter
from html import escape

from llm_evals import scenario
from llm_evals.config import DATA, ROOT

CHART = ROOT / "docs/images/coverage.svg"
README = ROOT / "README.md"
START, END = "<!-- results:start -->", "<!-- results:end -->"
LAUNCH_BAR, RELEASE_FLOOR = 0.70, 0.65


def kappa(pairs):
    """Cohen's kappa: agreement left over after removing what chance alone would give."""
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    left, right = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    chance = sum(left[k] * right[k] for k in left) / n**2
    return (observed - chance) / (1 - chance) if chance < 1 else 0.0


def grader_trust(weeks):
    import json

    labels = json.loads((DATA / "golden/m3-owner-labels.json").read_text())
    owner = {r["id"]: r["verdict"] for r in labels}
    judge = {r["id"]: r["verdict"] for r in scenario.read("m3-judge")["rows"]}
    if owner.keys() != judge.keys():
        raise ValueError("Grader and owner must have judged the same answers")
    real, lazy = weeks["W5"]["real_judge"], weeks["W5"]["injected_all_pass"]
    return {
        "n": len(owner),
        "owner_fails": sum(v == "fail" for v in owner.values()),
        "agreement": real["agreement"],
        "false_passes": real["false_passes"],
        "kappa": kappa([(owner[k], judge[k]) for k in owner]),
        "always_pass_agreement": lazy["agreement"],
        "always_pass_false_passes": lazy["false_passes"],
    }


def scorer_attempts():
    """Validation outcome of every scorer version, in the order they were tried."""
    names = ("initial", "second", "third", "fourth")
    runs = [scenario.read(f"fact-v2-{n}-validation") for n in names] + [scenario.read("fact-v2-validation")]
    return [r["summary"]["passes"] for r in runs]


def predictions(weeks, recall):
    """Each pre-registered prediction next to the measurement. Verdicts are rules, not opinions."""

    def verdict(*checks):
        return "Right" if all(checks) else "Partly" if any(checks) else "Wrong"

    w1, w2, w3, w4, w5 = (weeks[k] for k in ("W1", "W2", "W3", "W4", "W5"))
    before, after = w1["reference"], w1["traffic_shift"]
    stale = w2["answer_comparison"]["w2_mixed"]["superseded_citation_rate"]
    mixed = w2["semantic_comparison"]["before"]
    search, model = w3["recall_gate"], w4["coverage"]
    swap, real = w5["swapped_judge"], w5["real_judge"]
    blocked = lambda gate: "blocked it" if gate["blocked"] else "did not block it"
    return [
        (
            "Launch",
            "Search misses its 85% bar",
            f"Search found the right page for {recall:.0%}",
            verdict(recall < 0.85),
        ),
        (
            "W1 · New user questions",
            "Refusals rise, search scores fall",
            (
                f"Refusals {before['refusal']:.0%} → {after['refusal']:.0%}, "
                f"mean score {before['mean_top_score']:.1f} → {after['mean_top_score']:.1f}"
            ),
            verdict(after["refusal"] > before["refusal"], after["mean_top_score"] < before["mean_top_score"]),
        ),
        (
            "W2 · Outdated docs left in",
            "At least 30% of answers cite old pages, coverage below 50%",
            f"{stale:.0%} cite old pages, coverage {mixed:.0%} by meaning",
            verdict(stale >= 0.30, mixed < 0.50),
        ),
        (
            "W3 · Cheaper search",
            "Recall drops 10+ points, gate blocks it",
            f"Recall {search['before']:.0%} → {search['after']:.0%}, gate {blocked(search)}",
            verdict(search["change"] <= -0.10, search["blocked"]),
        ),
        (
            "W4 · Cheaper model",
            "Coverage drops 5 to 15 points, gate likely blocks it",
            (
                f"Coverage {model['before']:.0%} → {model['after']:.0%} by exact wording "
                f"on {model['n']} questions, gate {blocked(model)}"
            ),
            verdict(-0.15 <= model["change"] <= -0.05, model["blocked"]),
        ),
        (
            "W5 · Different AI grader",
            "Pass rate rises, agreement with me falls",
            (
                f"Pass rate {w5['real_pass_rate']:.0%} → {w5['swap_pass_rate']:.0%}, "
                f"agreement {real['agreement']:.0%} → {swap['agreement']:.0%}"
            ),
            verdict(w5["swap_pass_rate"] > w5["real_pass_rate"], swap["agreement"] < real["agreement"]),
        ),
    ]


def prediction_lines(rows):
    return [
        "| Change | Predicted before the run | Measured | Prediction |",
        "|---|---|---|---|",
        *[f"| {a} | {b} | {c} | **{d}** |" for a, b, c, d in rows],
    ]


def trust_lines(t):
    return [
        "| Check on the same answers I labelled | AI grader | A grader that always says pass |",
        "|---|---:|---:|",
        f"| Agrees with me | {t['agreement']:.0%} | {t['always_pass_agreement']:.0%} |",
        (
            f"| Bad answers it let through | {t['false_passes']} of {t['owner_fails']} | "
            f"{t['always_pass_false_passes']} of {t['owner_fails']} |"
        ),
        f"| Agreement beyond chance (Cohen's kappa) | {t['kappa']:.2f} | 0.00 |",
    ]


def coverage_groups(semantic, weeks):
    fixed = weeks["W2"]["answer_comparison"]["w2_current_only"]["phrase_coverage"]
    return [
        (
            "Launch check, 150 questions",
            semantic["phrase_coverage"],
            semantic["semantic_coverage"],
            LAUNCH_BAR,
        ),
        (
            "Outdated docs removed, 30 questions",
            fixed,
            weeks["W2"]["semantic_comparison"]["after"],
            RELEASE_FLOOR,
        ),
    ]


def chart(groups):
    """Paired bars with a tick at the minimum. Carries its own background for GitHub dark mode."""
    left, width = 200, 500
    parts = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 350" role="img" '
            'font-family="system-ui,-apple-system,Segoe UI,sans-serif">'
        ),
        "<title>Required facts covered, scored by exact wording and by meaning</title>",
        '<rect width="800" height="350" rx="8" fill="#fcfcfb"/>',
        (
            '<text x="28" y="40" font-size="20" font-weight="700" fill="#0b0b0b">'
            "Same answers, different scorer</text>"
        ),
        (
            '<text x="28" y="64" font-size="14" fill="#52514e">'
            "Share of required facts found in the assistant’s answers</text>"
        ),
    ]
    y = 104
    for label, exact, meaning, bar in groups:
        parts.append(
            f'<text x="28" y="{y}" font-size="15" font-weight="600" fill="#0b0b0b">{escape(label)}</text>'
        )
        for i, (name, value, color) in enumerate(
            (("Exact wording", exact, "#a5a49f"), ("By meaning", meaning, "#2a78d6"))
        ):
            top, w = y + 14 + i * 28, value * width
            parts.append(
                f'<text x="{left - 12}" y="{top + 16}" font-size="14" text-anchor="end" fill="#52514e">{name}</text>'
            )
            parts.append(
                f'<path d="M{left} {top}h{w - 4:.1f}a4 4 0 0 1 4 4v14a4 4 0 0 1 -4 4H{left}z" fill="{color}"/>'
            )
            parts.append(
                f'<text x="{left + w + 8:.1f}" y="{top + 16}" font-size="14" font-weight="700" fill="#0b0b0b" '
                f'stroke="#fcfcfb" stroke-width="5" paint-order="stroke">{value:.0%}</text>'
            )
        x = left + bar * width
        parts.append(
            f'<path d="M{x} {y + 6}V{y + 70}" stroke="#0b0b0b" stroke-width="2" stroke-dasharray="4 3"/>'
        )
        parts.append(
            f'<text x="{x}" y="{y}" font-size="13" text-anchor="middle" fill="#52514e">minimum {bar:.0%}</text>'
        )
        y += 122
    return "\n".join([*parts, "</svg>"]) + "\n"


def readme_block(groups, trust, weeks, attempts):
    launch, refresh = groups
    kb = weeks["W2"]["answer_comparison"]
    return [
        START,
        "<!-- Generated by `uv run evals portfolio-report`. Do not edit by hand. -->",
        "![Required facts covered, scored by exact wording and by meaning](docs/images/coverage.svg)",
        "",
        (
            f"**The launch check failed at {launch[1]:.0%} against a {launch[3]:.0%} minimum. The test was wrong, "
            f"so I fixed the test.** It matched exact phrases, so correct answers in other words scored zero. I built a scorer that checks meaning, rejected "
            f"{attempts.count(False)} versions that failed validation, and rescored the same saved answers: "
            f"{launch[2]:.0%}."
        ),
        "",
        (
            f"**Then the docs changed.** With old and new pages mixed, "
            f"{kb['w2_mixed']['superseded_citation_rate']:.0%} of answers cited outdated guidance. Removing the old "
            f"pages brought that to {kb['w2_current_only']['superseded_citation_rate']:.0%}, with {refresh[2]:.0%} of "
            f"required facts covered."
        ),
        "",
        (
            "**Can the AI grader be trusted?** I labelled "
            f"{trust['n']} answers myself and compared. {trust['agreement']:.0%} agreement sounds good, but always "
            f"saying “pass” would score {trust['always_pass_agreement']:.0%}. What matters is that it let through "
            f"{trust['false_passes']} of the {trust['owner_fails']} bad answers. {trust['owner_fails']} is a small "
            "number, so I treat this as a minimum check."
        ),
        END,
    ]


def write_readme(lines):
    text = README.read_text()
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError("README needs exactly one results block")
    head, rest = text.split(START)
    README.write_text(head + "\n".join(lines) + rest.split(END)[1])
