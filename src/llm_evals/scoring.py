"""Versioned grading overlay. Never rewrite the owner's review records."""

import hashlib
import json

from llm_evals import golden, metrics

RULES = golden.GOLDEN / "scoring-v1.json"
LOCK = golden.GOLDEN / "eval.lock"


def digest():
    files = [
        golden.CANDIDATES,
        golden.LOCKED,
        golden.GOLDEN / "human-check.json",
        RULES,
        golden.ROOT / "docs/adlc/gate.md",
        golden.ROOT / "config/evals.yaml",
        golden.ROOT / "src/llm_evals/scoring.py",
        golden.ROOT / "src/llm_evals/metrics.py",
    ]
    return {str(f.relative_to(golden.ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def verify():
    hashes = digest()
    if hashes != json.loads(LOCK.read_text()):
        raise ValueError("Evaluation inputs differ from the M2 lock")
    return hashlib.sha256(LOCK.read_bytes()).hexdigest()


def cases(snapshot="A", paired=False):
    if snapshot not in ("A", "B"):
        raise ValueError(snapshot)
    rules = json.loads(RULES.read_text())
    for row in golden.load_candidates()["items"]:
        qid = row["id"]
        decision = rules["snapshot_b"].get(qid, {})
        if (paired or snapshot == "B") and "exclude" in decision:
            continue
        if row["slice"] == "normal":
            edits = rules["alternatives"].get(qid, {})
            facts = []
            for f in row["key_facts"]:
                if f not in edits:
                    facts.append(f)
                elif edits[f]:
                    facts.append(f + "|" + edits[f])
            row["key_facts"] = facts
            if snapshot == "B":
                if not row["still_true_in_b"] and not decision.get("evidence"):
                    raise ValueError(f"Unverified B reference {qid}")
                path = (
                    decision["evidence"].split(":", 1)[1].split("#")[0] if decision else row["source"]["path"]
                )
                row["source"] = {"path": path, "evidence": decision.get("evidence")}
        elif snapshot == "B" and row["slice"] == "changed":
            for key in ("key_facts", "reference_answer", "source"):
                row[key] = row[key + "_b"]
        yield row


def report():
    rules = json.loads(RULES.read_text())
    result = {
        "original": golden.audit(golden.load_candidates())["normal_a"],
        "b_excluded": [k for k, v in rules["snapshot_b"].items() if "exclude" in v],
        "b_verified": [k for k, v in rules["snapshot_b"].items() if "evidence" in v],
    }
    for snap in "AB":
        rows = [r for r in cases(snap) if r["answerable"]]
        missing = [r["id"] for r in rows if metrics.fact_coverage(r["reference_answer"], r["key_facts"]) != 1]
        result[snap] = {"answerable": len(rows), "reference_misses": missing}
    return result
