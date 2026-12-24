"""Build the portfolio report and presentation directly from recorded results."""

import json
from html import escape
from statistics import mean

from llm_evals import fact_eval, launch_report, scenario, scoring, story
from llm_evals.config import DATA, ROOT


def verified_semantic_score(facts, validation):
    runs = ROOT / "reports/runs"
    baseline_path = runs / "m3-launch.json"
    if (
        facts["launch_sha256"] != fact_eval.sha(baseline_path)
        or facts["validation_sha256"] != fact_eval.sha(runs / "fact-v2-validation.json")
        or facts["scorer"] != validation["scorer"]
        or facts["scorer"] != fact_eval.settings()
        or not validation["summary"]["passes"]
    ):
        raise ValueError("Semantic results must match the recorded baseline and validated scorer")
    if "summary" not in facts:
        return None
    baseline = {row["id"]: row for row in scenario.read("m3-launch")["rows"]}
    cases = {case["id"]: case for case in scoring.cases()}
    rows = {row["id"]: row for row in facts["rows"]}
    if rows.keys() != cases.keys() or len(rows) != len(facts["rows"]):
        raise ValueError("Semantic results must cover every locked question exactly once")
    for qid, row in rows.items():
        case = cases[qid]
        original = baseline[qid]
        codes = row["codes"]
        count = len(case.get("key_facts", []))
        expected = codes.count("P") / count if case["answerable"] and count else None
        if (
            len(codes) != count
            or set(codes) - set("PMC")
            or row["coverage"] != expected
            or (original["answer"]["status"] != "answered" and "P" in codes)
            or row["old_coverage"] != original["coverage"]
            or row["slice"] != case["slice"]
            or row["status"] != original["answer"]["status"]
        ):
            raise ValueError(f"Inconsistent semantic result for {qid}")
    selected = [row for row in rows.values() if row["coverage"] is not None]
    coverage = mean(row["coverage"] for row in selected)
    return {
        "completed": len(rows),
        "semantic_coverage": coverage,
        "phrase_coverage": mean(row["old_coverage"] for row in selected),
        "coverage_bar": 0.70,
        "coverage_pass": coverage >= 0.70,
        "by_slice": {
            name: mean(row["coverage"] for row in selected if row["slice"] == name)
            for name in ("normal", "changed")
        },
    }


def guarded_followup():
    path = ROOT / "reports/runs/m7-version-decision-guarded.json"
    if not path.exists():
        return []
    run = scenario.read(path.stem)
    if (
        run["adoption"] != "hold"
        or run["facts"]["all_answerable"]["after"] is None
        or "changed" not in run["claim_support"]
    ):
        return []
    coverage = run["facts"]
    audit = run["claim_support"]
    scope = audit["changed"]
    before, after = scope["before"], scope["after"]
    claim_before = before["supported"] / before["total"]
    claim_after = after["supported"] / after["total"]
    audit_detail = (
        f"The completed audit covered all {audit['scored']} delivered answers."
        if audit["after"] is not None
        else (
            f"The overall claim audit reached {audit['scored']}/{audit['expected_for_recorded_answers']} "
            "delivered answers before the free-tier quota blocked it. The changed-document claim audit is complete."
        )
    )
    lines = [
        "## Follow-up · New prompt for changed documents, rejected",
        "",
        (
            f"The guarded prompt was evaluated on the same {run['answers']} questions with fixed retrieval. "
            "It kept baseline refusals and reused baseline answers when a proposed replacement failed validation."
        ),
        "",
        "| Check | Baseline | Guarded |",
        "|---|---:|---:|",
        *[
            f"| {label} fact coverage | {coverage[key]['before']:.1%} | {coverage[key]['after']:.1%} |"
            for label, key in (
                ("Changed documents", "changed"),
                ("Standard questions", "normal"),
                ("Overall", "all_answerable"),
            )
        ],
        (
            f"| Claim support on {scope['answers']} changed-document answers | "
            f"{claim_before:.1%} ({before['supported']}/{before['total']}) | "
            f"{claim_after:.1%} ({after['supported']}/{after['total']}) |"
        ),
        f"| Out-of-scope refusal | {run['policy']['refusal']['before']:.0%} | {run['policy']['refusal']['after']:.0%} |",
        f"| Valid citation IDs | {run['policy']['citation']['before']:.0%} | {run['policy']['citation']['after']:.0%} |",
        *(
            [f"| Overall claim support | {audit['before']:.1%} | {audit['after']:.1%} |"]
            if audit["after"] is not None
            else []
        ),
        "",
        "The changed-document coverage increase was small and its confidence interval included zero. "
        "Standard coverage and changed-document claim support fell, so the baseline remains the selected version. "
        + audit_detail,
        "",
        (
            "The [launch rules](adlc/gate.md) alone would not have blocked this prompt, because each drop was within "
            "their 5-point tolerance. I used a stricter rule for this optional change: improve the changed-document "
            "answers and lower nothing else. That rule was written for this follow-up and was not pre-registered. "
            "A second prompt also adds cost and upkeep, and an uncertain gain did not justify it."
        ),
        "",
        "[Paired scorecard](../reports/runs/m7-version-decision-guarded.json)",
        "",
    ]
    return lines


def reference_sensitivity(facts):
    flagged = json.loads((DATA / "golden/reference-audit.json").read_text())
    changed = {row["id"]: row["coverage"] for row in facts["rows"] if row["slice"] == "changed"}
    guarded = {row["id"]: row["score"] for row in scenario.read("m7-version-facts-guarded")["rows"]}
    ids = changed.keys() - flagged.keys()
    measured = scenario.paired_gate(
        {key: changed[key] for key in ids}, {key: guarded[key] for key in ids}, floor=0.0
    )
    lo, hi = measured["interval95"]
    direction = "increase" if measured["change"] > 0 else "decrease"
    interpretation = (
        f"The {direction} remains uncertain."
        if lo <= 0 <= hi and measured["change"]
        else "The comparison recorded no difference."
        if measured["change"] == 0
        else f"The interval excludes zero for this {direction}."
    )
    return [
        "## Reference quality audit",
        "",
        "A source recheck found these issues in the frozen changed-document set. The original scores remain.",
        "",
        *[
            f"- `{qid}` · {note['issue']} [Snapshot A](../data/docs/A/{note['source']})"
            for qid, note in flagged.items()
        ],
        "",
        (
            f"Excluding these cases on both sides leaves {measured['n']} changed questions. "
            f"Baseline coverage is {measured['before']:.1%} and guarded coverage is {measured['after']:.1%} "
            f"(paired 95% interval {lo * 100:+.1f} to {hi * 100:+.1f} percentage points). "
            f"{interpretation} The standard-question regression is unaffected. "
            "The baseline decision holds. This is a post-hoc sensitivity check. "
            "A fresh quality claim for changed guidance needs revised references and a new evaluation version."
        ),
        "",
    ]


def build():
    launch = launch_report.report()
    facts = scenario.read("m3-fact-v2")
    validation_run = scenario.read("fact-v2-validation")
    semantic = verified_semantic_score(facts, validation_run)
    answerable = [r for r in facts["rows"] if r["slice"] != "out_of_scope"]
    scored = [r for r in answerable if "coverage" in r]
    if semantic is None:
        credit = sum(r["coverage"] for r in scored)
        low = credit / len(answerable)
        high = (credit + len(answerable) - len(scored)) / len(answerable)
        semantic = {
            "phrase_coverage": mean(r["old_coverage"] for r in answerable),
            "semantic_coverage": None,
            "completed": len(facts["rows"]),
            "coverage_bar": 0.70,
        }
        pending = f"{len(scored)}/{len(answerable)} answerable cases scored. Possible final coverage {low:.1%}–{high:.1%}."
    else:
        pending = ""
    observed = launch["observed"]
    audit = launch["claim_progress"]
    fail = [key for key, check in launch["checks"].items() if check["status"] != "pass" and key != "coverage"]
    verdict = "PENDING" if pending else "PASS" if not fail and semantic["coverage_pass"] else "NO-GO"
    semantic_text = "Pending" if pending else f"{semantic['semantic_coverage']:.1%}"
    report = scenario.run()
    matrix = scenario.read("m4-fault-drill")
    validation = validation_run["summary"]
    confirmation_path = ROOT / "reports/runs/fact-v2-unseen.json"
    confirmation = scenario.read("fact-v2-unseen") if confirmation_path.exists() else {}
    if confirmation and confirmation["scorer"] != facts["scorer"]:
        raise ValueError("Untouched confirmation used a different scorer")
    holdout = confirmation.get("summary")
    holdout_text = (
        f" The untouched confirmation set matched {holdout['correct']}/{holdout['facts']} "
        f"with {holdout['false_credit']} false credits."
        if holdout
        else ""
    )
    section_scores = (
        f"Semantic coverage was {semantic['by_slice']['normal']:.1%} on normal questions and "
        f"{semantic['by_slice']['changed']:.1%} on changed-document questions. The latter is the priority for follow-up."
        if not pending
        else pending
    )
    weeks = report["weeks"]
    w1, w2, w3, w4, w5 = (weeks[key] for key in ("W1", "W2", "W3", "W4", "W5"))
    paired = w3["recall_gate"]
    dev = w4["coverage"]
    compare = w5.get("swapped_judge")
    judge_result = (
        f"Real swap agreement {w5['real_judge']['agreement']:.0%} → {compare['agreement']:.0%}. "
        f"The alternative judge recorded {compare['false_passes']} false passes and changed "
        f"{len(w5['changed_verdicts'])} individual verdicts."
        if compare
        else "The all-pass control triggered on false passes. The real model swap remains incomplete."
    )
    kb = w2.get("answer_comparison")
    refresh = w2["semantic_comparison"]
    kb_result = (
        f"Stale citations {kb['w2_mixed']['superseded_citation_rate']:.0%} → "
        f"{kb['w2_current_only']['superseded_citation_rate']:.0%} after removing stale pages. "
        f"Fact coverage by meaning {refresh['before']:.1%} → {refresh['after']:.1%}, above the "
        f"{story.RELEASE_FLOOR:.0%} floor. The gain is uncertain because its interval includes zero. "
        f"Exact wording scored the same answers {kb['w2_mixed']['phrase_coverage']:.1%} → "
        f"{kb['w2_current_only']['phrase_coverage']:.1%}."
        if kb
        else "The comparison is measured at retrieval. The citation prediction remains open."
    )
    stale_mixed = (
        kb["w2_mixed"]["superseded_citation_rate"] if kb else w2["w2_mixed"]["superseded_context_rate"]
    )
    stale_current = (
        kb["w2_current_only"]["superseded_citation_rate"]
        if kb
        else w2["w2_current_only"]["superseded_context_rate"]
    )
    stale_label = "answers cite outdated guidance" if kb else "questions retrieve outdated guidance"
    claims = audit["supported_claims_seen"] / audit["claims_seen"]
    facts_line = f"{semantic['phrase_coverage']:.1%} → {semantic_text}"
    followup_lines = guarded_followup()
    gap = story.refusal_gap()
    trust = story.grader_trust(weeks)
    attempts = story.scorer_attempts()
    predicted = story.predictions(weeks, observed["recall_at_5"])
    groups = story.coverage_groups(semantic, weeks)
    lines = [
        "# Launch decision and incident notes",
        "",
        (
            f"**{verdict} on the semantic run.** Coverage comparison {facts_line} on the same "
            f"{semantic['completed']} saved responses. The coverage bar is {semantic['coverage_bar']:.0%}."
        ),
        "",
        section_scores,
        "",
        "| Launch check | Measured | Bar |",
        "|---|---:|---:|",
        f"| Reference page in top 5 | {observed['recall_at_5']:.1%} | 85% |",
        f"| Out-of-scope refused | {observed['refused_out_of_scope']}/{observed['out_of_scope_n']} | 80% |",
        f"| Valid citation IDs | {observed['citation_validity']:.1%} | 95% |",
        f"| Claim support in delivered answers | {audit['supported_claims_seen']}/{audit['claims_seen']} | 85% |",
        f"| Key-fact coverage v2 | {semantic_text} | 70% |",
        f"| Owner-grader agreement | {launch['checks']['judge_agreement']['value']:.0%} | 80% |",
        "",
        (
            f"The semantic grader matched {validation['correct']}/{validation['facts']} development fact labels "
            f"and credited {validation['false_credit']} false facts. The questions were separate from the release set. "
            "Earlier versions were revised against these kinds of examples, so this is a targeted validation. "
            "Claim support and required-fact coverage measure different properties." + holdout_text
        ),
        "",
        "| Week | Signal and decision |",
        "|---|---|",
        f"| W0 · Launch | The original phrase gate failed. Semantic result **{verdict}**. |",
        (
            f"| W1 · Traffic shift | Replaying a larger share of out-of-scope requests raised refusals "
            f"from {w1['reference']['refusal']:.1%} to {w1['traffic_shift']['refusal']:.1%}. "
            "Review incoming topics before changing the answer threshold. |"
        ),
        (
            f"| W2 · Stale documents | Superseded passages appeared in "
            f"{w2['w2_mixed']['superseded_context_rate']:.0%} of changed-question retrievals. {kb_result} |"
        ),
        (
            f"| W3 · Search config | Recall {paired['before']:.0%} → {paired['after']:.0%}. "
            f"The recall gate {'blocked' if paired['blocked'] else 'did not block'} this variant. "
            "Review ranking and run answer checks before promoting it. |"
        ),
        (
            f"| W4 · Generator swap | Dev phrase coverage {dev['before']:.1%} → {dev['after']:.1%} "
            f"on {dev['n']} paired cases, scored by exact wording only. The interval includes zero. |"
        ),
        f"| W5 · Grader swap | {judge_result} |",
        "",
        (
            f"The fault replay classified {matrix['correct']}/{matrix['total']} scripted cases with "
            f"{matrix['false_alarms']} false alarms. It checks single-fault wiring against recorded traffic. "
            "It does not estimate production detection performance."
        ),
        "",
        "## Predictions against results",
        "",
        (
            "I wrote these [predictions](adlc/gate.md) before the runs. The wrong ones taught me the most: this search "
            "setup was sturdier than I expected, and swapping the grader changed individual verdicts while the "
            "averages stayed flat."
        ),
        "",
        *story.prediction_lines(predicted),
        "",
        "The W4 prediction was informed by the earlier model bake-off, and W4 replays that same bake-off.",
        "",
        "## Can the AI grader be trusted?",
        "",
        (
            f"I labelled {trust['n']} answers without seeing the automatic scores, then compared. "
            "Agreement alone is misleading when most answers are good, so I check it against a grader that always "
            "says pass."
        ),
        "",
        *story.trust_lines(trust),
        "",
        (
            f"The bad answers it let through are the number to watch. With only {trust['owner_fails']} bad answers in "
            "the sample, this is a minimum check. More labelled failures would make it stronger. "
            "My [AI judges study](https://github.com/sean-mas/llm-judge-reliability) shows how misleading raw "
            "agreement can be on harder material."
        ),
        "",
        *story.fix_lines(),
        *followup_lines,
        *(reference_sensitivity(facts) if followup_lines and not pending else []),
        "## Evidence",
        "",
        "- [Launch rules and original predictions](adlc/gate.md)",
        "- [Original scorecard](../reports/runs/m3-launch-decision.json)",
        "- [Semantic rescore](../reports/runs/m3-fact-v2.json)",
        "- [Grader validation](../reports/runs/fact-v2-validation.json)",
        *(["- [Untouched confirmation](../reports/runs/fact-v2-unseen.json)"] if confirmation else []),
        "- [Incident measurements](../reports/runs/m5-scenario.json)",
        "- [Meaning-based rescore after the document refresh](../reports/runs/m5-knowledge-facts.json)",
        "- [Wrong-refusal fixes](../reports/runs/m8-refusal-decision.json)",
        "- [Fault drill](../reports/runs/m4-fault-drill.json)",
        "- [Evidently measurements](../reports/runs/m5-evidently.json)",
        "",
    ]
    (ROOT / "docs/results.md").write_text("\n".join(lines))
    svg = story.chart(groups)
    story.CHART.parent.mkdir(parents=True, exist_ok=True)
    story.CHART.write_text(svg)
    story.write_readme(story.readme_block(groups, trust, weeks, attempts))
    figure = f'<div class="figure">{svg}</div>'
    slides = [
        (
            "My AI assistant failed its launch check",
            "The test was wrong. I had to prove it.",
            "Evaluating an Azure documentation assistant, before launch and through five simulated changes.",
            "",
        ),
        (
            "What this project is for",
            "To show how I evaluate an AI system",
            "The assistant is the example. The process is the point, including where the results were bad.",
            table(("Step", "In this project"), story.PROCESS),
        ),
        (
            "Test each part, so a failure has an address",
            "Search → decide → answer → check",
            "",
            table(
                ("Part", "Question it answers", "Result", "Minimum"),
                [
                    ("Search", "Was the right page found?", f"{observed['recall_at_5']:.0%}", "85%"),
                    (
                        "Decide",
                        "Were off-topic questions refused?",
                        f"{observed['refused_out_of_scope'] / observed['out_of_scope_n']:.0%}",
                        "80%",
                    ),
                    ("Answer", "Do the sources back each claim?", f"{claims:.0%}", "85%"),
                    ("Answer", "Are the required facts there?", f"{semantic['phrase_coverage']:.0%}", "70%"),
                ],
            ),
        ),
        (
            "Correct answers were scoring zero",
            f"{semantic['phrase_coverage']:.0%} covered, {semantic['coverage_bar']:.0%} needed",
            (
                "The failed answers showed why. The scorer matched exact phrases, so a right answer in other words got no "
                "credit. The minimum stayed where it was. The scorer had to change."
            ),
            "",
        ),
        (
            "I tested the new scorer before trusting it",
            f"{attempts.count(False)} versions rejected, 1 accepted",
            (
                f"The accepted version matched {validation['correct']} of {validation['facts']} labels. On a separate "
                f"set it had never seen, it matched {holdout['correct']} of {holdout['facts']} and never credited a "
                "wrong fact."
            ),
            "",
        ),
        ("Same answers, better measurement", "", "", figure),
        (
            "I check the AI grader against my own labels",
            f"{trust['agreement']:.0%} agreement can mislead",
            "",
            table(
                (f"On {trust['n']} answers I labelled", "AI grader", "Always says pass"),
                [
                    ("Agrees with me", f"{trust['agreement']:.0%}", f"{trust['always_pass_agreement']:.0%}"),
                    (
                        "Bad answers let through",
                        f"{trust['false_passes']} of {trust['owner_fails']}",
                        f"{trust['always_pass_false_passes']} of {trust['owner_fails']}",
                    ),
                ],
            ),
        ),
        (
            "After launch, the documentation changed",
            f"{stale_mixed:.0%} → {stale_current:.0%} of {stale_label}",
            (
                f"Old and new pages were mixed in the search index. Removing the old ones fixed the citations, with "
                f"{refresh['after']:.0%} of required facts covered."
            ),
            bars([("Old and new pages", stale_mixed), ("New pages only", stale_current)]),
        ),
        (
            "I wrote predictions first. Several were wrong.",
            "",
            "",
            table(("Change", "Measured", "Prediction"), [(a, c, d) for a, _, c, d in predicted]),
        ),
        (
            "My launch questions were too tidy",
            f"Wrong refusals: {gap['launch'] / gap['launch_n']:.0%} there, {gap['casual'] / gap['casual_n']:.0%} on casual questions",
            (
                "The assistant refused real questions because its search looked unsure. New questions, typed the way "
                "busy people type, showed a far bigger problem than my launch check had."
            ),
            bars(
                [
                    ("Launch questions", gap["launch"] / gap["launch_n"]),
                    ("Casual questions", gap["casual"] / gap["casual_n"]),
                ]
            ),
        ),
        (
            "I tried two fixes and shipped neither",
            "My limit: one more off-topic answer",
            "",
            table(
                ("On unseen questions", "Real ones answered", "Off-topic answered", "Decision"),
                [
                    (
                        r["name"],
                        f"{r['before']} → {r['after']} of {r['n']}",
                        f"{r['off']['before']} → {r['off']['after']} of {r['off']['n']}",
                        r["decision"].capitalize(),
                    )
                    for r in story.fix_attempts()
                ],
            ),
        ),
        (
            "What I can’t claim yet",
            "",
            "",
            table(
                ("Open point", "What would settle it"),
                [
                    ("It works for real users", "Live traffic. Mine is simulated."),
                    (
                        "The AI grader is reliable",
                        f"More than {trust['owner_fails']} bad answers in my labels.",
                    ),
                    ("Wrong refusals are fixed", "A fix that passes on new questions."),
                ],
            ),
        ),
    ]
    cards = [
        f"<section><small>LLM EVALUATION, STEP BY STEP</small><h1>{escape(a)}</h1>"
        + (f"<strong>{escape(b)}</strong>" if b else "")
        + (f"<p>{escape(c)}</p>" if c else "")
        + f"{visual}</section>"
        for a, b, c, visual in slides
    ]
    deck = ROOT / "docs/presentation.html"
    deck.write_text(SLIDES + "".join(cards) + "</body></html>\n")
    return verdict


def table(head, rows):
    cells = lambda tag, row: "".join(f"<{tag}>{escape(v)}</{tag}>" for v in row)
    body = "".join(f"<tr>{cells('td', row)}</tr>" for row in rows)
    return f"<table><thead><tr>{cells('th', head)}</tr></thead><tbody>{body}</tbody></table>"


def bars(rows):
    labels = ", ".join(f"{label} {value:.0%}" for label, value in rows)
    items = "".join(
        f'<div><span>{escape(label)}</span><progress max="1" value="{value:.8f}"></progress>'
        f"<b>{value:.0%}</b></div>"
        for label, value in rows
    )
    return f'<div class="bars" role="img" aria-label="{escape(labels)}">{items}</div>'


SLIDES = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Azure landing zone assistant · production evals</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}body{margin:0;font:clamp(18px,2.5vw,32px)/1.4 system-ui,sans-serif;color:#f1f5f9;background:#0d1b2a}
section{min-height:100vh;padding:9vh 10vw;display:flex;flex-direction:column;justify-content:center;
border-bottom:1px solid #2e4255;break-after:page}
small{color:#75dec5;font-size:.55em;font-weight:700;letter-spacing:.12em}
h1{max-width:20ch;font-size:2.05em;line-height:1.06;margin:.6em 0}
strong{color:#75dec5;font-size:1.35em}p{max-width:51ch;color:#cad6e2}
table{border-collapse:collapse;margin-top:1em;font-size:.68em;max-width:1050px}
th,td{text-align:left;padding:.5em 1.4em .5em 0;border-bottom:1px solid #2e4255}th{color:#75dec5}
.figure svg{width:min(100%,900px);display:block}
.bars{display:grid;gap:.5em;width:min(100%,660px);font-size:.72em}
.bars div{display:grid;grid-template-columns:7.1em 1fr 2.6em;align-items:center;gap:.6em}
.bars progress{width:100%;height:.7em;accent-color:#75dec5}
@page{size:13.333in 7.5in;margin:0}
@media print{body{font-size:28px;-webkit-print-color-adjust:exact;print-color-adjust:exact}
section{height:7.5in;min-height:0;padding:0.8in 1.1in}section:last-child{break-after:auto}}
</style></head><body>"""
