"""Build the portfolio report and presentation directly from recorded results."""

import json
from html import escape
from statistics import mean

from llm_evals import fact_eval, launch_report, scenario, scoring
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
        return [], None
    run = scenario.read(path.stem)
    if (
        run["adoption"] != "hold"
        or run["facts"]["all_answerable"]["after"] is None
        or "changed" not in run["claim_support"]
    ):
        return [], None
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
        "## Follow-up · Keep the baseline",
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
        "[Paired scorecard](../reports/runs/m7-version-decision-guarded.json)",
        "",
    ]
    slide = (
        "Keep a change only when the trade-off holds",
        "Baseline retained",
        (
            f"Changed-document coverage rose to {coverage['changed']['after']:.1%}. "
            f"Standard coverage fell to {coverage['normal']['after']:.1%}. "
            + (
                f"Overall claim support fell from {audit['before']:.1%} to {audit['after']:.1%}."
                if audit["after"] is not None
                else f"Claim support on changed documents fell to {claim_after:.1%}."
            )
        ),
    )
    return lines, slide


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
    kb_result = (
        f"Stale citations {kb['w2_mixed']['superseded_citation_rate']:.0%} → "
        f"{kb['w2_current_only']['superseded_citation_rate']:.0%} after removing stale pages. "
        f"Snapshot-B phrase coverage {kb['w2_mixed']['phrase_coverage']:.1%} → "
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
    stale_label = "answers cite stale guidance" if kb else "questions retrieve stale guidance"
    facts_line = f"{semantic['phrase_coverage']:.1%} → {semantic_text}"
    followup_lines, followup_slide = guarded_followup()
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
            f"on {dev['n']} paired cases. The interval includes zero. |"
        ),
        f"| W5 · Grader swap | {judge_result} |",
        "",
        (
            f"The fault replay classified {matrix['correct']}/{matrix['total']} scripted cases with "
            f"{matrix['false_alarms']} false alarms. It checks single-fault wiring against recorded traffic. "
            "It does not estimate production detection performance."
        ),
        "",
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
        "- [Fault drill](../reports/runs/m4-fault-drill.json)",
        "- [Evidently measurements](../reports/runs/m5-evidently.json)",
        "",
    ]
    (ROOT / "docs/results.md").write_text("\n".join(lines))
    slides = [
        (
            "Can we release the Azure landing zone assistant?",
            f"Baseline launch decision · {verdict}",
            "A production evaluation project using public Microsoft documentation.",
        ),
        (
            "Make each failure visible",
            "Retrieve → decide → answer → verify",
            "Measure page recall, refusals, citation IDs, supported claims and required facts separately.",
        ),
        (
            "The first gate caught a real measurement problem",
            facts_line,
            "Exact phrases undercounted acceptable answers. The same saved responses were rescored by meaning.",
        ),
        (
            "Validate the scorer before using it",
            f"{validation['correct']}/{validation['facts']} separate validation labels",
            "Check paraphrases, missing facts, contradictions, scope and older versus newer guidance.",
        ),
        (
            "Track a change in what users ask",
            f"{w1['reference']['refusal']:.0%} → {w1['traffic_shift']['refusal']:.0%} refusal",
            "The observed change came from the replayed traffic mix. The assistant stayed fixed.",
        ),
        (
            "Trace stale evidence back to the index",
            f"{stale_mixed:.0%} → {stale_current:.0%} of {stale_label}",
            "Rebuilding the index with only the current snapshot removed exposure to superseded passages.",
        ),
        (
            "Compare alternatives on identical cases",
            f"{paired['before']:.0%} → {paired['after']:.0%} recall",
            f"The search variant did not justify the predicted drop. {judge_result}",
        ),
        followup_slide
        or (
            "Keep the release decision reproducible",
            verdict,
            "Replay the evidence offline, regenerate the scorecard and review observed limitations before release.",
        ),
    ]
    visuals = {
        1: '<div class="pipeline"><span>Search</span><span>Evidence gate</span>'
        "<span>Generate</span><span>Evaluate</span></div>",
        4: bars(
            [
                ("Reference", w1["reference"]["refusal"]),
                ("Shifted traffic", w1["traffic_shift"]["refusal"]),
            ]
        ),
        5: bars(
            [
                ("Mixed index", stale_mixed),
                ("Current-only index", stale_current),
            ]
        ),
    }
    cards = [
        f"<section><small>LLM EVALUATION IN PRODUCTION</small><h1>{escape(a)}</h1>"
        f"<strong>{escape(b)}</strong><p>{escape(c)}</p>{visuals.get(i, '')}</section>"
        for i, (a, b, c) in enumerate(slides)
    ]
    deck = ROOT / "docs/presentation.html"
    deck.write_text(SLIDES + "".join(cards) + "</body></html>\n")
    return verdict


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
.pipeline{display:flex;flex-wrap:wrap;gap:.4em}.pipeline span{padding:.4em .65em;border:1px solid #75dec5;
border-radius:.4em;font-size:.68em}
.bars{display:grid;gap:.5em;width:min(100%,660px);font-size:.72em}
.bars div{display:grid;grid-template-columns:7.1em 1fr 2.6em;align-items:center;gap:.6em}
.bars progress{width:100%;height:.7em;accent-color:#75dec5}
@page{size:13.333in 7.5in;margin:0}
@media print{body{font-size:28px;-webkit-print-color-adjust:exact;print-color-adjust:exact}
section{height:7.5in;min-height:0;padding:0.8in 1.1in}section:last-child{break-after:auto}}
</style></head><body>"""
