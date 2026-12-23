"""Paired v1/v2 prompt comparison on fixed launch retrieval."""

import hashlib
import json
from collections import Counter
from math import fsum
from statistics import mean
from types import SimpleNamespace

import yaml

from llm_evals import assistant, baseline, fact_eval, grader, llm, metrics, scenario, scoring, system_config
from llm_evals.chunking import Chunk, chunk_snapshot
from llm_evals.config import DATA, ROOT
from llm_evals.retrieval import Hit, SearchResult

RUN = baseline.RUNS / "m7-version-candidate.json"
DEV = baseline.RUNS / "m7-version-dev.json"
FACT = baseline.RUNS / "m7-version-facts.json"
CLAIMS = baseline.RUNS / "m7-version-claims.json"
REPORT = baseline.RUNS / "m7-version-decision.json"


def read(path):
    return json.loads(path.read_text())


def claim_config():
    return yaml.safe_load((ROOT / "config/evals.yaml").read_text())["judge"]


def config():
    return system_config.load({"name": "v2-version-aware", "prompt": {"version": "answer_v2"}})


def progress(path, metadata):
    if not path.exists():
        return {**metadata, "rows": []}
    run = read(path)
    if any(run.get(k) != v for k, v in metadata.items()):
        raise ValueError(f"Checkpoint inputs changed for {path.name}")
    return run


def dev():
    fixture = DATA / "dev/versioned-answers.json"
    cfg = config()
    run = {"fixture": fact_eval.sha(fixture), "config": cfg, "rows": []}
    for item in read(fixture):
        hits = [
            Hit(Chunk(f"A:fixture.md#{i}", text, "Development fixture", "Reference", "", "fixture.md", "A"))
            for i, text in enumerate(item["text"])
        ]
        index = SimpleNamespace(search=lambda _q, h=hits: SearchResult(h, len(h), False))
        for version in ("answer_v1", "answer_v2"):
            variant = system_config.deep_merge(cfg, {"prompt": {"version": version}})
            answer = assistant.Assistant(variant, index).ask(item["question"]).to_dict()
            run["rows"].append({"id": item["id"], "version": version, "answer": answer})
        baseline.write(DEV, run)
    source = {r["id"]: r for r in read(fixture)}
    for version in ("answer_v1", "answer_v2"):
        rows = [r for r in run["rows"] if r["version"] == version]
        payload = [
            {**source[r["id"]], "answer": r["answer"]["text"]}
            for r in rows
            if source[r["id"]]["facts"] and r["answer"]["status"] == "answered"
        ]
        codes = {r["id"]: r["codes"] for r in fact_eval.evaluate(payload, claim_config()["model"])}
        for r in rows:
            f = source[r["id"]]["facts"]
            r["score"] = (
                codes.get(r["id"], "M" * len(f)).count("P") / len(f)
                if f
                else float(r["answer"]["status"] == "abstained")
            )
    run["summary"] = {
        v: mean(r["score"] for r in run["rows"] if r["version"] == v) for v in ("answer_v1", "answer_v2")
    }
    baseline.write(DEV, run)
    return run["summary"]


def generate(guarded=False):
    development = read(DEV)
    if (
        not development.get("summary")
        or development["summary"]["answer_v2"] < development["summary"]["answer_v1"]
    ):
        raise ValueError("Candidate must match or beat v1 on the separate development fixture")
    cfg = config()
    search = read(baseline.SEARCH)
    locked = scoring.verify()
    rows = {r["id"]: r for r in search["rows"]}
    index = baseline.RecordedIndex(rows)
    previous = read(baseline.RUNS / "m3-launch.json")
    if search["evaluation"] != locked or previous["evaluation"] != locked:
        raise ValueError("Comparison requires the frozen baseline")
    original = {r["id"]: r["answer"] for r in previous["rows"]}
    run = progress(
        RUN,
        {
            "evaluation": locked,
            "search_sha256": fact_eval.sha(baseline.SEARCH),
            "config": cfg,
            "prompt_sha256": fact_eval.sha(ROOT / "prompts/answer_v2.md"),
        },
    )
    done = {r["id"] for r in run["rows"]}
    cases = sorted(scoring.cases(), key=lambda c: {"changed": 0, "out_of_scope": 1, "normal": 2}[c["slice"]])
    exhausted = {}
    for c in cases:
        qid = c["id"]
        if qid in done or (guarded and original[qid]["status"] != "answered"):
            continue
        host = (original[qid]["generator"] or {}).get("served_by")
        if host in exhausted:
            continue
        # Pin the observed host where v1 generated. A new host would confound the paired comparison.
        active = system_config.deep_merge(cfg, {"generator": {"model": host, "backup": []}}) if host else cfg
        try:
            answer = assistant.Assistant(active, index).ask(c["question"]).to_dict()
        except llm.QuotaExhausted as exc:
            exhausted[host] = str(exc)
            continue
        if (answer["reason"] == "gate: weak evidence") != rows[qid]["weak"]:
            raise ValueError("Evidence gate differs from the recorded baseline")
        run["rows"].append({"id": qid, "slice": c["slice"], "answer": answer})
        baseline.write(RUN, run)
        print(len(run["rows"]), qid, answer["status"], flush=True)
    run["complete"] = len(run["rows"]) == len(cases)
    baseline.write(RUN, run)
    if exhausted:
        raise llm.QuotaExhausted("; ".join(exhausted.values()))
    return {"completed": len(run["rows"])}


def choose_answer(reference, proposed):
    """A candidate can replace only a delivered answer, and must pass the same citation gate."""
    if reference["status"] != "answered":
        return reference
    return proposed if proposed and proposed["status"] == "answered" else reference


def answers_for(run, guarded):
    raw = {r["id"]: r["answer"] for r in run["rows"]}
    if not guarded:
        return raw, set()
    original = {r["id"]: r["answer"] for r in read(baseline.RUNS / "m3-launch.json")["rows"]}
    eligible = {qid for qid, answer in original.items() if answer["status"] != "answered"} | raw.keys()
    effective = {qid: choose_answer(original[qid], raw.get(qid)) for qid in sorted(eligible)}
    reused = {qid for qid, answer in effective.items() if answer is original[qid]}
    return effective, reused


def artifact(path, guarded):
    return path.with_name(path.stem + "-guarded" + path.suffix) if guarded else path


def answer_fingerprints(answers):
    chunks = {chunk.id: chunk.text for chunk in chunk_snapshot("A")}
    fingerprints = {}
    for qid, answer in answers.items():
        evidence = {
            source["id"]: chunks[source["id"]]
            for source in answer["sources"]
            if source["n"] in answer["cited"]
        }
        record = json.dumps({"answer": answer, "cited_evidence": evidence}, sort_keys=True)
        fingerprints[qid] = hashlib.sha256(record.encode()).hexdigest()
    return fingerprints


def verify_grade_inputs(rows, fingerprints):
    for row in rows:
        if row["id"] not in fingerprints or row.get("answer_sha256") != fingerprints[row["id"]]:
            raise ValueError(f"Grade belongs to a different answer or evidence: {row['id']}")


def semantic(guarded=False):
    run = read(RUN)
    launch = read(baseline.RUNS / "m3-fact-v2.json")
    validated = read(fact_eval.VALIDATED)
    if (
        run["evaluation"] != scoring.verify()
        or not validated["summary"]["passes"]
        or validated["scorer"] != fact_eval.settings()
        or launch["scorer"] != fact_eval.settings()
    ):
        raise ValueError("Need the same validated scorer and cases")
    cases = {c["id"]: c for c in scoring.cases()}
    path = artifact(FACT, guarded)
    out = progress(
        path,
        {
            "evaluation": run["evaluation"],
            "prompt_sha256": run["prompt_sha256"],
            "scorer": fact_eval.settings(),
        },
    )
    source, reused = answers_for(run, guarded)
    fingerprints = answer_fingerprints(source)
    verify_grade_inputs(out["rows"], fingerprints)
    original = {r["id"]: r for r in launch["rows"]}
    known = {r["id"] for r in out["rows"]}
    todo = []
    for qid, answer in source.items():
        c = cases[qid]
        if qid in known or not c["answerable"]:
            continue
        if qid in reused:
            prior = original[qid]
            out["rows"].append(
                {
                    "id": qid,
                    "score": prior["coverage"],
                    "codes": prior["codes"],
                    "baseline_reused": True,
                    "answer_sha256": fingerprints[qid],
                }
            )
        elif answer["status"] != "answered":
            out["rows"].append(
                {
                    "id": qid,
                    "score": 0.0,
                    "codes": "M" * len(c["key_facts"]),
                    "answer_sha256": fingerprints[qid],
                }
            )
        else:
            todo.append(
                {
                    "id": qid,
                    "question": c["question"],
                    "answer": answer["text"],
                    "reference": c["reference_answer"],
                    "facts": c["key_facts"],
                }
            )
    baseline.write(path, out)
    for r in fact_eval.evaluate(todo, claim_config()["model"]):
        r["score"] = r["codes"].count("P") / len(r["codes"])
        r["answer_sha256"] = fingerprints[r["id"]]
        out["rows"].append(r)
        baseline.write(path, out)
        print("facts", len(out["rows"]), r["id"], flush=True)
    return {"scored": len(out["rows"])}


def claims(guarded=False):
    run = read(RUN)
    cfg = claim_config()
    prompt = ROOT / "prompts/judge_v1.md"
    path = artifact(CLAIMS, guarded)
    out = progress(
        path,
        {
            "evaluation": run["evaluation"],
            "prompt_sha256": run["prompt_sha256"],
            "judge": cfg,
            "rubric": fact_eval.sha(prompt),
        },
    )
    known = {r["id"] for r in out["rows"]}
    chunks = {c.id: c.text for c in chunk_snapshot("A")}
    cases = {c["id"]: c for c in scoring.cases()}
    source, reused = answers_for(run, guarded)
    fingerprints = answer_fingerprints(source)
    verify_grade_inputs(out["rows"], fingerprints)
    previous = {r["id"]: r for r in read(baseline.RUNS / "m3-launch-judge.json")["rows"]}
    for qid, answer in source.items():
        c = cases[qid]
        if qid in known or not c["answerable"] or answer["status"] != "answered":
            continue
        if qid in reused:
            out["rows"].append({**previous[qid], "baseline_reused": True, "answer_sha256": fingerprints[qid]})
            baseline.write(path, out)
            continue
        payload = {
            "question": c["question"],
            "answer": answer["text"],
            "reference": c["reference_answer"],
            "citations": {
                f"S{s['n']}": chunks[s["id"]] for s in answer["sources"] if s["n"] in answer["cited"]
            },
            "status": answer["status"],
        }
        rubric = prompt.read_text()
        try:
            judgment = grader.judge_example(qid, payload, cfg, rubric, llm)
        except ValueError as exc:
            if str(exc) != "Pass requires supported claims":
                raise
            # Repair an inconsistent response under the existing rubric.
            reminder = (
                "\nReturn the individual factual claims, including unsupported claims. "
                "A pass requires at least one claim, and every claim must be supported."
            )
            judgment = grader.judge_example(qid, payload, cfg, rubric + reminder, llm)
            judgment["consistency_retry"] = True
        out["rows"].append({**judgment, "answer_sha256": fingerprints[qid]})
        baseline.write(path, out)
        print("claims", len(out["rows"]), qid, flush=True)
    return {"scored": len(out["rows"])}


def report(guarded=False):
    launch_path = baseline.RUNS / "m3-launch.json"
    old = read(launch_path)
    previous = read(baseline.RUNS / "m3-fact-v2.json")
    run = read(RUN)
    if (
        run["evaluation"] != old["evaluation"]
        or run["evaluation"] != scoring.verify()
        or run["search_sha256"] != old["search_sha256"]
        or run["search_sha256"] != fact_eval.sha(baseline.SEARCH)
        or run["prompt_sha256"] != fact_eval.sha(ROOT / "prompts/answer_v2.md")
        or previous["launch_sha256"] != fact_eval.sha(launch_path)
        or previous["validation_sha256"] != fact_eval.sha(fact_eval.VALIDATED)
    ):
        raise ValueError("Guarded comparison inputs do not match the recorded experiment")
    cases = {r["id"]: r for r in scoring.cases()}
    facts_path = artifact(FACT, guarded)
    provenance = {key: run[key] for key in ("evaluation", "prompt_sha256")}
    fact_run = progress(facts_path, {**provenance, "scorer": previous["scorer"]})
    facts = {}
    for row in fact_run["rows"]:
        qid, codes = row["id"], row["codes"]
        count = len(cases[qid].get("key_facts", [])) if qid in cases else 0
        if qid in facts or not count or len(codes) != count or set(codes) - set("PMC"):
            raise ValueError(f"Invalid candidate fact grade for {qid}")
        facts[qid] = codes.count("P") / count
        if row["score"] != facts[qid]:
            raise ValueError(f"Inconsistent candidate fact grade for {qid}")
    old_facts = {r["id"]: r["coverage"] for r in previous["rows"] if r["coverage"] is not None}
    old_answers = {r["id"]: r["answer"] for r in old["rows"]}
    answers, reused = answers_for(run, guarded)
    fingerprints = answer_fingerprints(answers)
    verify_grade_inputs(fact_run["rows"], fingerprints)
    paired = {}
    for name in ("changed", "normal", "all_answerable"):
        ids = {
            k
            for k, r in cases.items()
            if r["answerable"] and (name == "all_answerable" or r["slice"] == name)
        }
        if ids <= facts.keys():
            paired[name] = scenario.paired_gate(
                {k: old_facts[k] for k in ids},
                {k: facts[k] for k in ids},
                floor=0.70 if name == "all_answerable" else 0.0,
            )
        else:
            completed = ids & facts.keys()
            points = fsum(facts[k] for k in completed)
            paired[name] = {
                "scored": len(completed),
                "total": len(ids),
                "before": mean(old_facts[k] for k in ids),
                "after": None,
                "upper_bound": (points + len(ids - completed)) / len(ids),
            }
    policy = {}
    out_of_scope = {qid for qid, c in cases.items() if not c["answerable"]}
    if out_of_scope <= answers.keys():
        policy["refusal"] = {
            v: mean(rs[qid]["status"] == "abstained" for qid in out_of_scope)
            for v, rs in (("before", old_answers), ("after", answers))
        }
    if cases.keys() == answers.keys():
        policy["citation"] = {
            v: mean(
                bool(a["cited"]) and all(1 <= n <= len(a["sources"]) for n in a["cited"])
                for a in rs.values()
                if a["status"] != "abstained"
            )
            for v, rs in (("before", old_answers), ("after", answers))
        }
        policy["answerable_answer_rate"] = {
            v: mean(a["status"] == "answered" for qid, a in rs.items() if cases[qid]["answerable"])
            for v, rs in (("before", old_answers), ("after", answers))
        }
    claims_path = artifact(CLAIMS, guarded)
    support = progress(
        claims_path,
        {**provenance, "judge": claim_config(), "rubric": fact_eval.sha(ROOT / "prompts/judge_v1.md")},
    )["rows"]
    verify_grade_inputs(support, fingerprints)
    delivered = {k for k, a in answers.items() if a["status"] == "answered" and cases[k]["answerable"]}
    all_claims = [c for r in support for c in r["claims"]]
    scored_claims = {r["id"] for r in support}
    if len(scored_claims) != len(support) or not scored_claims <= delivered:
        raise ValueError("Unexpected or duplicate candidate claim grades")
    complete_claims = cases.keys() == answers.keys() and delivered == scored_claims
    previous_claim_run = read(baseline.RUNS / "m3-launch-judge.json")
    if previous_claim_run["launch_sha256"] != fact_eval.sha(launch_path):
        raise ValueError("Baseline claims belong to a different launch run")
    old_claims = previous_claim_run["summary"]["faithfulness"]
    changed = {k for k, c in cases.items() if c["slice"] == "changed"}
    original_rows = {r["id"]: r for r in old["rows"]}
    phrase = None
    if changed <= answers.keys():
        current = {
            qid: metrics.fact_coverage(
                answers[qid]["text"] if answers[qid]["status"] == "answered" else "",
                cases[qid]["key_facts"],
            )
            for qid in changed
        }
        phrase = {
            "before": mean(original_rows[k]["coverage"] for k in changed),
            "after": mean(current.values()),
            "n": len(changed),
        }
    result = {
        "evaluation": run["evaluation"],
        "answers": len(answers),
        "raw_candidate_answers": len(run["rows"]),
        "baseline_answers_reused": len(reused),
        "guarded": guarded,
        "facts": paired,
        "recall_at_5": old["summary"]["recall_at_5"],
        "unchanged_retrieval": True,
        "policy": policy,
        "changed_phrase_diagnostic": phrase,
        "candidate_statuses": dict(Counter(a["status"] for a in answers.values())),
        "citation_rejections": sorted(qid for qid, a in answers.items() if a["status"] == "rejected"),
        "claim_support": {
            "scored": len(support),
            "expected_for_recorded_answers": len(delivered),
            "before": old_claims,
            "after": mean(c["supported"] for c in all_claims)
            if complete_claims and all_claims and all(r["claims"] for r in support)
            else None,
        },
        "providers": dict(
            Counter((a["generator"] or {}).get("served_by", "local gate") for a in answers.values())
        ),
    }
    if guarded:
        previous_claim_rows = {r["id"]: r["claims"] for r in previous_claim_run["rows"]}
        changed_ids = changed & previous_claim_rows.keys()
        changed_support = {r["id"]: r["claims"] for r in support if r["id"] in changed_ids}
        if changed_support.keys() == changed_ids:
            before = [c["supported"] for qid in changed_ids for c in previous_claim_rows[qid]]
            after = [c["supported"] for qid in changed_ids for c in changed_support[qid]]
            if before and after and all(changed_support.values()):
                result["claim_support"]["changed"] = {
                    "answers": len(changed_ids),
                    "before": {"supported": sum(before), "total": len(before)},
                    "after": {"supported": sum(after), "total": len(after)},
                }
    result["audit_complete"] = (
        paired["changed"]["after"] is not None
        and paired["normal"]["after"] is not None
        and set(policy) == {"refusal", "citation", "answerable_answer_rate"}
        and result["claim_support"]["after"] is not None
    )
    checks = {f"{k}_preserved": m["after"] >= m["before"] for k, m in policy.items()}
    for key, label in (
        ("changed", "changed_improved"),
        ("normal", "normal_preserved"),
        ("all_answerable", "overall_preserved"),
    ):
        if paired[key]["after"] is not None:
            delta = paired[key]["change"]
            checks[label] = delta > 0 if key == "changed" else delta >= 0
    if result["claim_support"]["after"] is not None:
        checks["claims_preserved"] = result["claim_support"]["after"] >= old_claims
    scoped = result["claim_support"].get("changed")
    if scoped:
        before, after = scoped["before"], scoped["after"]
        checks["changed_claims_preserved"] = (
            after["supported"] * before["total"] >= before["supported"] * after["total"]
        )
    result["adoption_checks"] = checks
    result["adoption"] = (
        "hold" if not all(checks.values()) else "pass" if result["audit_complete"] else "pending"
    )
    baseline.write(artifact(REPORT, guarded), result)
    return result
