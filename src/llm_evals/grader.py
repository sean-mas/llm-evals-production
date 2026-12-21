"""Run the frozen judge rubric and compare to independently supplied human decisions."""

import json
from collections import Counter


def parse(text):
    obj = json.loads(text)
    claims = obj["claims"]
    if obj["verdict"] not in ("pass", "fail") or not isinstance(claims, list) or not obj.get("reason"):
        raise ValueError("Invalid evaluation")
    for claim in claims:
        if (
            not claim["text"]
            or type(claim["supported"]) is not bool
            or not isinstance(claim["sources"], list)
            or (claim["supported"] and not claim["sources"])
        ):
            raise ValueError("Invalid claim")
    if obj["verdict"] == "pass" and (not claims or not all(c["supported"] for c in claims)):
        raise ValueError("Pass requires supported claims")
    return obj


def agreement(judgments, labels, expected):
    def by_id(rows):
        result = {r["id"]: r["verdict"] for r in rows}
        if (
            len(result) != len(rows)
            or set(result) != set(expected)
            or set(result.values()) - {"pass", "fail"}
        ):
            raise ValueError("Need exactly one pass or fail per sampled answer")
        return result

    judge, owner = by_id(judgments), by_id(labels)
    if not owner or len(set(owner.values())) < 2:
        raise ValueError("Both positive and negative labels required to check error types")
    counts = Counter((owner[k], judge[k]) for k in owner)
    fp, fn = counts["fail", "pass"], counts["pass", "fail"]
    n = len(owner)
    return {
        "n": n,
        "agreement": (n - fp - fn) / n,
        "false_passes": fp,
        "false_fails": fn,
        "passes_gate": (n - fp - fn) / n >= 0.8 and fp <= 2,
    }


def judge_example(qid, payload, cfg, prompt, llm):
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": json.dumps(payload)}]
    temperature = cfg["temperature"]
    extra = cfg.get("request", {})
    budget = 1800
    reply = llm.lookup(cfg["model"], messages, temperature=temperature, max_tokens=budget, **extra)
    if reply is None:
        # The free tier rejects a single request over its 1,000 output-token ceiling.
        budget = 950
        reply = llm.complete(cfg["model"], messages, temperature=temperature, max_tokens=budget, **extra)
    format_retry = False
    try:
        row = parse(reply.text)
    except (ValueError, KeyError, TypeError):
        # Keep the rubric fixed. A shorter serialization can fit the same output cap.
        format_retry = True
        budget = 950
        concise = dict(messages[-1])
        concise["content"] += (
            "\nReturn compact, valid JSON. Use at most 15 words for the reason "
            "and summarize each atomic claim concisely. Preserve separate claims."
        )
        reply = llm.complete(
            cfg["model"], [messages[0], concise], temperature=temperature, max_tokens=budget, **extra
        )
        row = parse(reply.text)
    for claim in row["claims"]:
        if claim["supported"] and not set(claim["sources"]) <= set(payload["citations"]):
            raise ValueError(f"{qid}: judge attributed support to an unavailable citation")
    return {"id": qid, "model": reply.model, "max_tokens": budget, "format_retry": format_retry, **row}


def validate(labels, *, model=None, output=None):
    """Keep owner labels out of the model input. Store every result before requesting the next."""
    import hashlib

    import yaml

    from llm_evals import answer_review, baseline, llm
    from llm_evals.config import ROOT

    ids = baseline.label_ids()
    agreement(labels, labels, ids)
    prompt = (ROOT / "prompts/judge_v1.md").read_text()
    cfg = yaml.safe_load((ROOT / "config/evals.yaml").read_text())["judge"]
    if model:
        cfg["model"] = model
        cfg["request"] = {"extra": {"reasoning_effort": "low"}}
    output = output or baseline.RUNS / "m3-judge.json"
    results = []
    examples = list(answer_review.examples())
    run = {
        "judge": cfg,
        "rubric_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "examples_sha256": hashlib.sha256(json.dumps(examples, sort_keys=True).encode()).hexdigest(),
        "rows": results,
    }
    for example in examples:
        payload = {k: example[k] for k in ("question", "answer", "reference", "citations", "status")}
        results.append(judge_example(example["id"], payload, cfg, prompt, llm))
        baseline.write(output, run)
    run["summary"] = agreement(results, labels, ids)
    baseline.write(output, run)
    return run["summary"]


def launch_faithfulness(available=False):
    """Score support per claim on the completed launch run with the validated judge."""
    import hashlib

    import yaml

    from llm_evals import baseline, llm, scoring
    from llm_evals.chunking import chunk_snapshot
    from llm_evals.config import ROOT

    validation = json.loads((baseline.RUNS / "m3-judge.json").read_text())
    if not validation.get("summary", {}).get("passes_gate"):
        raise ValueError("The judge must pass the owner-label gate first")
    path = baseline.RUNS / "m3-launch.json"
    launch = json.loads(path.read_text())
    cases = {c["id"]: c for c in scoring.cases()}
    rows = {r["id"]: r for r in launch["rows"]}
    if len(rows) != len(launch["rows"]) or not rows.keys() <= cases.keys():
        raise ValueError("The launch baseline has unexpected rows")
    if not available and (not launch["complete"] or rows.keys() != cases.keys()):
        raise ValueError("The launch baseline is incomplete")
    if launch["evaluation"] != scoring.verify():
        raise ValueError("Launch evaluation inputs changed")
    prompt = (ROOT / "prompts/judge_v1.md").read_text()
    cfg = yaml.safe_load((ROOT / "config/evals.yaml").read_text())["judge"]
    rubric = hashlib.sha256(prompt.encode()).hexdigest()
    if validation["judge"] != cfg or validation["rubric_sha256"] != rubric:
        raise ValueError("The configured judge differs from the validated judge")
    chunks = {c.id: c.text for c in chunk_snapshot("A")}
    run = {
        "judge": cfg,
        "rubric_sha256": rubric,
        "launch_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "rows": [],
    }
    out = (ROOT / "storage" if available else baseline.RUNS) / "m3-launch-judge.json"
    for qid, row in rows.items():
        case, answer = cases[qid], row["answer"]
        if not case["answerable"] or answer["status"] != "answered":
            continue
        example = {
            "question": case["question"],
            "answer": answer["text"],
            "reference": case["reference_answer"],
            "citations": {
                f"S{s['n']}": chunks[s["id"]] for s in answer["sources"] if s["n"] in answer["cited"]
            },
            "status": answer["status"],
        }
        run["rows"].append(judge_example(qid, example, cfg, prompt, llm))
        baseline.write(out, run)
        print(len(run["rows"]), qid, flush=True)
    claims = [c for row in run["rows"] for c in row["claims"]]
    empty = sum(not row["claims"] for row in run["rows"])
    # An answered question with no extracted claims needs inspection, not a favorable denominator.
    run["summary"] = {
        "answers_scored": len(run["rows"]),
        "claims": len(claims),
        "supported_claims": sum(c["supported"] for c in claims),
        "answers_without_claims": empty,
        "faithfulness": sum(c["supported"] for c in claims) / len(claims) if claims and not empty else None,
    }
    baseline.write(out, run)
    return run["summary"]
