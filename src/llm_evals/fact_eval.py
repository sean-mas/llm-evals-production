"""Versioned semantic fact coverage for frozen answer runs."""

import hashlib
import json
import re
from collections import Counter
from statistics import mean

import yaml

from llm_evals import baseline, llm, scoring
from llm_evals.config import DATA, ROOT

VALIDATION = DATA / "dev/fact-scorer-check.json"
CONFIRMATION = DATA / "dev/fact-scorer-confirmation.json"
PROMPT = ROOT / "prompts/fact_coverage_v2.md"
EXCLUSIVITY = ROOT / "prompts/fact_exclusivity_v2.md"
VALIDATED = baseline.RUNS / "fact-v2-validation.json"
RESULT = baseline.RUNS / "m3-fact-v2.json"
BATCH_SIZE = 4
PARAMETERS = {"temperature": 0, "max_tokens": 700}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def settings():
    return {
        "model": yaml.safe_load((ROOT / "config/evals.yaml").read_text())["judge"]["model"],
        "request": PARAMETERS,
        "batch_size": BATCH_SIZE,
        "prompt": sha(PROMPT),
        "exclusivity_prompt": sha(EXCLUSIVITY),
        "validation_set": sha(VALIDATION),
        "confirmation_set": sha(CONFIRMATION),
        "implementation": sha(ROOT / "src/llm_evals/fact_eval.py"),
    }


def parse(text, cases):
    response = json.loads(text)
    keys = {f"{r['id']}.{i}" for r in cases for i in range(1, len(r["facts"]) + 1)}
    if not isinstance(response, dict) or response.keys() != keys:
        raise ValueError("Wrong fact evaluation IDs")
    for key, value in response.items():
        if (
            not isinstance(value, list)
            or len(value) != 2
            or value[0] not in ("P", "M", "C")
            or not isinstance(value[1], str)
            or not value[1].strip()
        ):
            raise ValueError(f"Invalid fact judgment for {key}")
    return {r["id"]: [response[f"{r['id']}.{i}"] for i in range(1, len(r["facts"]) + 1)] for r in cases}


def evaluate(cases, model):
    prompt = PROMPT.read_text()
    for start in range(0, len(cases), BATCH_SIZE):
        batch = cases[start : start + BATCH_SIZE]
        items = [
            {
                **{k: r[k] for k in ("id", "question", "reference", "answer")},
                "facts": {f"{r['id']}.{i}": f for i, f in enumerate(r["facts"], 1)},
            }
            for r in batch
        ]
        messages = [{"role": "system", "content": prompt}, {"role": "user", "content": json.dumps(items)}]
        reply = llm.complete(model, messages, **PARAMETERS)
        try:
            result = parse(reply.text, batch)
        except (ValueError, TypeError):
            messages[-1]["content"] += (
                "\nReturn compact JSON with one array per fact ID. Keep explanations under six words."
            )
            result = parse(llm.complete(model, messages, **PARAMETERS).text, batch)
        restricted = {
            f"{r['id']}.{i}": {"fact": fact, "answer": r["answer"]}
            for r in batch
            for i, fact in enumerate(r["facts"], 1)
            if result[r["id"]][i - 1][0] == "P"
            and re.search(r"\b(only|alone|solely|exclusively|reserved for)\b", fact, re.IGNORECASE)
        }
        if restricted:
            safety = [
                {"role": "system", "content": EXCLUSIVITY.read_text()},
                {"role": "user", "content": json.dumps(restricted)},
            ]
            veto = json.loads(llm.complete(model, safety, **PARAMETERS).text)
            if (
                not isinstance(veto, dict)
                or veto.keys() != restricted.keys()
                or any(
                    not isinstance(v, list)
                    or len(v) != 2
                    or v[0] not in ("P", "C")
                    or not isinstance(v[1], str)
                    for v in veto.values()
                )
            ):
                raise ValueError("Invalid exclusivity check")
            for key, r in veto.items():
                if r[0] == "C":
                    qid, i = key.rsplit(".", 1)
                    result[qid][int(i) - 1] = r
        for r in batch:
            verdicts = result[r["id"]]
            yield {
                "id": r["id"],
                "codes": "".join(code for code, _ in verdicts),
                "reasons": [reason for _, reason in verdicts],
            }


def validate():
    cases = json.loads(VALIDATION.read_text()) + json.loads(CONFIRMATION.read_text())
    run = {"scorer": settings(), "rows": []}
    predicted = evaluate(cases, run["scorer"]["model"])
    confusion = Counter()
    for case, result in zip(cases, predicted, strict=True):
        result["expected"] = case["expected"]
        confusion.update(zip(case["expected"], result["codes"], strict=True))
        run["rows"].append(result)
        baseline.write(VALIDATED, run)
    total = sum(confusion.values())
    correct = sum(n for (gold, pred), n in confusion.items() if gold == pred)
    false_credit = sum(confusion[code, "P"] for code in "MC")
    run["summary"] = {
        "cases": len(cases),
        "facts": total,
        "correct": correct,
        "accuracy": correct / total,
        "false_credit": false_credit,
        "contradictions_credited": confusion["C", "P"],
        "passes": correct / total >= 0.9 and false_credit <= 1 and confusion["C", "P"] == 0,
        "confusion": {f"{gold}->{pred}": n for (gold, pred), n in sorted(confusion.items())},
    }
    confirmation = [row for row in run["rows"] if row["id"].startswith("h")]
    pairs = [(a, b) for row in confirmation for a, b in zip(row["expected"], row["codes"], strict=True)]
    matched = sum(a == b for a, b in pairs)
    unsafe = sum(a != "P" and b == "P" for a, b in pairs)
    run["summary"]["confirmation"] = {"facts": len(pairs), "correct": matched, "false_credit": unsafe}
    run["summary"]["passes"] &= matched / len(pairs) >= 0.90 and unsafe == 0
    baseline.write(VALIDATED, run)
    return run["summary"]


def score_launch():
    validation = json.loads(VALIDATED.read_text())
    if validation["scorer"] != settings() or not validation.get("summary", {}).get("passes"):
        raise ValueError("Validate this exact scorer before applying it to the baseline")
    path = baseline.RUNS / "m3-launch.json"
    launch = json.loads(path.read_text())
    cases = {r["id"]: r for r in scoring.cases()}
    if (
        not launch["complete"]
        or launch["evaluation"] != scoring.verify()
        or len(launch["rows"]) != len(cases)
        or {r["id"] for r in launch["rows"]} != cases.keys()
    ):
        raise ValueError("Need the complete locked launch baseline")
    rows = {}
    answered = []
    for row in launch["rows"]:
        qid = row["id"]
        c = cases[qid]
        status = row["answer"]["status"]
        facts = c.get("key_facts", [])
        rows[qid] = {"id": qid, "slice": c["slice"], "old_coverage": row["coverage"], "status": status}
        if c["answerable"] and status == "answered":
            answered.append(
                {
                    "id": qid,
                    "question": c["question"],
                    "reference": c["reference_answer"],
                    "answer": row["answer"]["text"],
                    "facts": facts,
                }
            )
        else:
            rows[qid].update(coverage=0.0 if c["answerable"] else None, codes="M" * len(facts))
    run = {"scorer": validation["scorer"], "validation_sha256": sha(VALIDATED), "launch_sha256": sha(path)}
    for i, r in enumerate(evaluate(answered, validation["scorer"]["model"]), 1):
        rows[r["id"]].update(
            coverage=r["codes"].count("P") / len(r["codes"]), codes=r["codes"], reasons=r["reasons"]
        )
        run["rows"] = list(rows.values())
        baseline.write(RESULT, run)
        if i % BATCH_SIZE == 0 or i == len(answered):
            print(f"{i}/{len(answered)} delivered answers scored", flush=True)
    selected = [r for r in rows.values() if r["coverage"] is not None]
    coverage = mean(r["coverage"] for r in selected)
    run["summary"] = {
        "completed": len(rows),
        "answerable": len(selected),
        "semantic_coverage": coverage,
        "phrase_coverage": mean(r["old_coverage"] for r in selected),
        "coverage_bar": 0.70,
        "coverage_pass": coverage >= 0.70,
        "by_slice": {
            name: mean(r["coverage"] for r in selected if r["slice"] == name)
            for name in ("normal", "changed")
        },
        "fact_codes": dict(Counter(code for row in selected for code in row["codes"])),
    }
    baseline.write(RESULT, run)
    return run["summary"]
