"""Tune the evidence threshold on practice questions, prove it on unseen ones, guard the launch set.

Every question is answered once with the threshold off. A threshold then only decides which of those
answers would have been stopped, so all options are compared on identical answers.
Rule written first: docs/adlc/refusal-fix.md.
"""

import json

from llm_evals import baseline, fact_eval, scenario, scoring, system_config
from llm_evals.config import DATA, ROOT

FIXTURES = {name: DATA / f"dev/refusal-{name}.json" for name in ("practice", "test", "fresh")}
OFF = -1000.0
OPTIONS = (0.0, -1.0, -2.0, -3.0, -4.0, -5.0, -6.0, -8.0, OFF)
REPORT = baseline.RUNS / "m8-refusal-decision.json"


def run_path(name):
    return baseline.RUNS / f"m8-refusal-{name}.json"


def read(path):
    return json.loads(path.read_text())


def questions(name):
    return read(FIXTURES[name])["questions"]


def config():
    return system_config.load({"name": "v1-threshold-off", "gate": {"min_score": OFF}})


def answer_fixture(name, cfg=None):
    from qdrant_client import QdrantClient

    from llm_evals.assistant import Assistant
    from llm_evals.retrieval import Encoders, Index

    if name == "test" and "chosen" not in read(run_path("practice")):
        raise ValueError("Choose the threshold on the practice set first")
    cfg = cfg or config()
    enc = Encoders.load(cfg["embedder"]["model"], cfg["reranker"]["model"])
    app = Assistant(cfg, Index(cfg, enc, QdrantClient(":memory:")))
    run = {"fixture_sha256": fact_eval.sha(FIXTURES[name]), "config": cfg, "rows": []}
    for q in questions(name):
        answer = app.ask(q["question"]).to_dict()
        row = {"id": q["id"], "answerable": q["answerable"], "answer": answer}
        if q["answerable"]:
            page = q["source"].split("#")[0]
            row["page_found"] = any(s["id"].split("#")[0] == page for s in answer["sources"])
        run["rows"].append(row)
        baseline.write(run_path(name), run)
        print(name, q["id"], round(answer["retrieval"]["gate"]["top_score"], 2), answer["status"], flush=True)
    return run


def delivered(row, threshold):
    """Whether the user would get this answer at a given threshold."""
    return (
        row["answer"]["retrieval"]["gate"]["top_score"] >= threshold and row["answer"]["status"] == "answered"
    )


def sweep(rows):
    return [
        {
            "threshold": None if t == OFF else t,
            "answered": sum(delivered(r, t) for r in rows if r["answerable"]),
            "off_topic_answered": sum(delivered(r, t) for r in rows if not r["answerable"]),
        }
        for t in OPTIONS
    ]


def choose(options):
    """The pre-written rule: at most one more off-topic answer, then most answers, then strictest."""
    today = options[0]
    allowed = [o for o in options if o["off_topic_answered"] <= today["off_topic_answered"] + 1]
    return max(allowed, key=lambda o: o["answered"])  # options run strict to loose, max keeps the first


def practice():
    run = answer_fixture("practice")
    run["sweep"] = sweep(run["rows"])
    run["chosen"] = choose(run["sweep"])
    baseline.write(run_path("practice"), run)
    return {"sweep": run["sweep"], "chosen": run["chosen"]}


def threshold(path=None):
    chosen = read(path or run_path("practice"))["chosen"]["threshold"]
    return OFF if chosen is None else chosen


def grade_facts(cases, answers):
    """Per-fact codes from the validated meaning-based scorer."""
    validation = scenario.read("fact-v2-validation")
    if validation["scorer"] != fact_eval.settings() or not validation["summary"]["passes"]:
        raise ValueError("Validate this exact scorer first")
    payload = [
        {
            "id": c["id"],
            "question": c["question"],
            "reference": c["reference_answer"],
            "answer": answers[c["id"]]["text"],
            "facts": c["key_facts"],
        }
        for c in cases
    ]
    return {r["id"]: r for r in fact_eval.evaluate(payload, validation["scorer"]["model"])}


def grade_claims(cases, answers):
    import yaml

    from llm_evals import grader, llm
    from llm_evals.chunking import chunk_snapshot

    cfg = yaml.safe_load((ROOT / "config/evals.yaml").read_text())["judge"]
    prompt = (ROOT / "prompts/judge_v1.md").read_text()
    chunks = {c.id: c.text for c in chunk_snapshot("A")}
    out = {}
    for c in cases:
        a = answers[c["id"]]
        example = {
            "question": c["question"],
            "answer": a["text"],
            "reference": c["reference_answer"],
            "citations": {f"S{s['n']}": chunks[s["id"]] for s in a["sources"] if s["n"] in a["cited"]},
            "status": a["status"],
        }
        out[c["id"]] = grader.judge_example(c["id"], example, cfg, prompt, llm)
        print("claims", c["id"], flush=True)
    return out


def grade(run, cases, path, t):
    """Facts for every deliverable answer, claims for the answers only the new setting lets through."""
    rows = {r["id"]: r for r in run["rows"]}
    answers = {k: r["answer"] for k, r in rows.items()}
    todo = [c for c in cases if c["answerable"] and delivered(rows[c["id"]], t)]
    facts = grade_facts(todo, answers)
    claims = grade_claims([c for c in todo if not delivered(rows[c["id"]], 0.0)], answers)
    for r in run["rows"]:
        if r["id"] in facts:
            r["codes"], r["reasons"] = facts[r["id"]]["codes"], facts[r["id"]]["reasons"]
        if r["id"] in claims:
            r["claims"] = claims[r["id"]]["claims"]
    run["graded"] = True
    baseline.write(path, run)


def test():
    """Attempt 1 on its unseen questions. Saved answers are reused, so only grading can resume."""
    path = run_path("test")
    run = read(path) if path.exists() else {}
    if len(run.get("rows", [])) != len(questions("test")):
        run = answer_fixture("test")
    grade(run, questions("test"), path, threshold())
    return report()


def score(row, facts, t):
    return row["codes"].count("P") / len(facts) if delivered(row, t) else 0.0


def support(rows):
    claims = [c for r in rows for c in r.get("claims", [])]
    return {"supported": sum(c["supported"] for c in claims), "claims": len(claims)}


def unseen_result(name, t):
    run, cases = read(run_path(name)), {q["id"]: q for q in questions(name)}
    if run["fixture_sha256"] != fact_eval.sha(FIXTURES[name]) or {r["id"] for r in run["rows"]} != set(cases):
        raise ValueError("Answers must cover the committed questions")
    ans = [r for r in run["rows"] if r["answerable"]]
    off = [r for r in run["rows"] if not r["answerable"]]

    def side(fn):
        return [{r["id"]: float(fn(r, x)) for r in ans} for x in (0.0, t)]

    return {
        "answered": scenario.paired_gate(*side(delivered), floor=0.0),
        "coverage": scenario.paired_gate(
            *side(lambda r, x: score(r, cases[r["id"]]["key_facts"], x)), floor=0.0
        ),
        "off_topic": {
            "n": len(off),
            "before": sum(delivered(r, 0.0) for r in off),
            "after": sum(delivered(r, t) for r in off),
        },
        "new_claims": support([r for r in ans if delivered(r, t) and not delivered(r, 0.0)]),
    }


def launch_result():
    t = threshold(SECOND_TUNE)
    cases = {c["id"]: c for c in scoring.cases()}
    old = {r["id"]: r for r in scenario.read("m3-launch")["rows"]}
    before = {
        r["id"]: r["coverage"] for r in scenario.read("m3-fact-v2")["rows"] if r["coverage"] is not None
    }
    run = read(run_path("launch"))
    if run["launch_sha256"] != fact_eval.sha(baseline.RUNS / "m3-launch.json"):
        raise ValueError("Launch retest belongs to a different baseline")
    new = {r["id"]: r for r in run["rows"]}
    after = {k: score(new[k], cases[k]["key_facts"], t) if k in new else v for k, v in before.items()}

    def answered(k):
        return (new[k] if k in new else old[k])["answer"]["status"] == "answered"

    off = [k for k, c in cases.items() if not c["answerable"]]
    base = scenario.read("m3-launch-judge")["summary"]
    added = support(run["rows"])
    return {
        "coverage": scenario.paired_gate(before, after, floor=0.65),
        "wrong_refusals": {
            "n": len(before),
            "before": sum(old[k]["answer"]["status"] != "answered" for k in before),
            "after": sum(not answered(k) for k in before),
        },
        "off_topic": {
            "n": len(off),
            "before": sum(old[k]["answer"]["status"] == "answered" for k in off),
            "after": sum(answered(k) for k in off),
        },
        "claims": {
            "supported": base["supported_claims"] + added["supported"],
            "claims": base["claims"] + added["claims"],
        },
        "new_claims": added,
    }


def rate(claims):
    return claims["supported"] / claims["claims"] if claims["claims"] else 0.0


def refused(off):
    return 1 - off["after"] / off["n"]


def unseen_checks(r):
    return {
        "fewer_wrong_refusals": r["answered"]["interval95"][0] > 0,
        "more_facts_covered": r["coverage"]["interval95"][0] > 0,
        "off_topic_still_refused": r["off_topic"]["after"] <= r["off_topic"]["before"] + 1
        and refused(r["off_topic"]) >= 0.80,
        "new_answers_supported": rate(r["new_claims"]) >= 0.85,
    }


def launch_holds(r):
    return r["coverage"]["change"] >= 0 and refused(r["off_topic"]) >= 0.80 and rate(r["claims"]) >= 0.85


def report():
    """Rebuild both decisions from saved answers and grades. Needs no model."""
    result = {"rule": "docs/adlc/refusal-fix.md"}
    for key, tuning, name in (
        ("looser_threshold", run_path("practice"), "test"),
        ("second_look", SECOND_TUNE, "fresh"),
    ):
        if not tuning.exists():
            continue
        tuned = read(tuning)
        if choose(sweep(tuned["rows"])) != tuned["chosen"]:
            raise ValueError("The chosen setting does not follow from the tuning answers")
        part = result[key] = {"sweep": tuned["sweep"], "chosen": tuned["chosen"]}
        if run_path(name).exists() and read(run_path(name)).get("graded"):
            part["unseen"] = unseen_result(name, threshold(tuning))
            part["checks"] = unseen_checks(part["unseen"])
            if (
                key == "second_look"
                and run_path("launch").exists()
                and read(run_path("launch")).get("graded")
            ):
                part["launch"] = launch_result()
                part["checks"]["launch_set_holds"] = launch_holds(part["launch"])
            passed = all(part["checks"].values())
            complete = "launch_set_holds" in part["checks"]
            part["decision"] = "reject" if not passed else "adopt" if complete else "launch check missing"
    baseline.write(REPORT, result)
    return result


# Attempt 2: strong evidence keeps the production prompt, weak evidence gets a second look.

SECOND_TUNE = baseline.RUNS / "m8-second-look-tuning.json"


def second_config(floor):
    look = {"min_score": floor, "prompt": "answer_v3"}
    return system_config.load({"name": "v2-second-look", "gate": {"second_look": look}})


def second_tune():
    """Re-ask only the weak questions of both used sets. The retrieved sources are replayed."""
    from llm_evals.assistant import Assistant

    cfg = second_config(OFF)
    run = {"config": cfg, "prompt_sha256": fact_eval.sha(ROOT / "prompts/answer_v3.md"), "rows": []}
    for name in ("practice", "test"):
        old = read(run_path(name))["rows"]
        hits = {r["id"]: r["answer"]["retrieval"] for r in old}
        app = Assistant(cfg, baseline.RecordedIndex(hits, questions(name)))
        for r in old:
            answer = r["answer"]
            if answer["retrieval"]["gate"]["top_score"] < 0:
                answer = app.ask(answer["question"]).to_dict()
                print(name, r["id"], r["answer"]["status"], "->", answer["status"], flush=True)
            run["rows"].append({"id": r["id"], "answerable": r["answerable"], "answer": answer})
            baseline.write(SECOND_TUNE, run)
    run["sweep"] = sweep(run["rows"])
    run["chosen"] = choose(run["sweep"])
    baseline.write(SECOND_TUNE, run)
    return {"sweep": run["sweep"], "chosen": run["chosen"]}


def fresh():
    """Attempt 2 on questions nobody tuned on. The questions come from an independent author."""
    path = run_path("fresh")
    cfg = second_config(threshold(SECOND_TUNE))
    run = read(path) if path.exists() else {}
    if len(run.get("rows", [])) != len(questions("fresh")):
        run = answer_fixture("fresh", cfg)
    grade(run, questions("fresh"), path, threshold(SECOND_TUNE))
    return report()


def launch():
    """Re-ask only the launch questions the threshold stopped. All other answers cannot change."""
    from llm_evals.assistant import Assistant

    t = threshold(SECOND_TUNE)
    cfg = second_config(t)
    search = {r["id"]: r for r in read(baseline.SEARCH)["rows"]}
    app = Assistant(cfg, baseline.RecordedIndex(search))
    run = {
        "evaluation": scoring.verify(),
        "launch_sha256": fact_eval.sha(baseline.RUNS / "m3-launch.json"),
        "config": cfg,
        "rows": [],
    }
    cases = {c["id"]: c for c in scoring.cases()}
    for r in scenario.read("m3-launch")["rows"]:
        gate = r["answer"]["retrieval"]["gate"]["top_score"]
        if r["answer"]["reason"] != "gate: weak evidence" or gate < t:
            continue
        c = cases[r["id"]]
        answer = app.ask(c["question"]).to_dict()
        run["rows"].append({"id": c["id"], "answerable": c["answerable"], "answer": answer})
        baseline.write(run_path("launch"), run)
        print("launch", c["id"], round(gate, 2), answer["status"], flush=True)
    grade(run, [cases[r["id"]] for r in run["rows"]], run_path("launch"), t)
    return report()
