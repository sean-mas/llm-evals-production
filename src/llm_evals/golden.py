"""Build the golden set: pick passages, have a third-maker model draft questions, check them, select.

Three slices, all from the docs themselves:
- normal: answerable from snapshot A (and usually still true in B)
- changed: the right answer differs between snapshot A (2024) and B (2026), for the knowledge-drift week
- out_of_scope: the assistant must refuse

Every drafting call is cached (llm.complete), so re-building never spends quota twice. Passages are
never filtered by whether *our* retriever finds them: that would bias the exam towards the system.
"""

import json
import os
import random
import re
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import yaml

from llm_evals import llm, metrics, snapshots
from llm_evals.chunking import Chunk, chunk_snapshot
from llm_evals.config import DATA, ROOT

GOLDEN = DATA / "golden"
DRAFTS = GOLDEN / "drafts.json"
CANDIDATES = GOLDEN / "candidates.json"
LOCKED = GOLDEN / "locked.json"  # owner-checked slices: reused verbatim so ids never shift
PROMPTS = ROOT / "prompts"
# v1 let through rewording-only pairs and questions saying "in the updated guidance" (spot check 2026-12-18)
CHANGED_PROMPT = "golden_changed_v2"
VERSION_HINT = re.compile(
    r"\b(updated?|new(er|est)?|latest|current(ly)?|now|still|old(er)?|previous(ly)?|20\d\d)\b", re.IGNORECASE
)
SETTINGS = yaml.safe_load((ROOT / "config" / "evals.yaml").read_text())["golden"]

WORD = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")


def words(text: str) -> list[str]:
    return WORD.findall(metrics.normalize(text).lower())


def jaccard(a: str, b: str) -> float:
    sa, sb = set(words(a)), set(words(b))
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def longest_shared_run(question: str, passage: str) -> int:
    """Longest run of consecutive words the question copies from the passage."""
    q, p = words(question), " " + " ".join(words(passage)) + " "
    best = 0
    for i in range(len(q)):
        for j in range(i + best + 1, len(q) + 1):
            if " " + " ".join(q[i:j]) + " " in p:
                best = j - i
            else:
                break
    return best


def fact_in(fact: str, text: str) -> bool:
    return metrics.fact_hits(text, [fact])[0]


# ---------- picking passages ----------


def _usable(c: Chunk) -> bool:
    lines = [ln for ln in c.text.splitlines() if ln.strip()]
    table = sum(ln.lstrip().startswith("|") for ln in lines) / max(len(lines), 1)
    links = len(re.findall(r"https?://", c.text))
    return len(c.text.split()) >= 80 and table < 0.6 and links < 8


def pick_passages(chunks: list[Chunk], n: int, per_page: int = 2, seed: int = 0) -> list[Chunk]:
    """Spread n passages over as many pages as possible: one per page first, then a second."""
    rng = random.Random(seed)
    by_page: dict[str, list[Chunk]] = defaultdict(list)
    for c in chunks:
        if _usable(c):
            by_page[c.path].append(c)
    pages = sorted(by_page)
    rng.shuffle(pages)
    for p in pages:
        rng.shuffle(by_page[p])
    picked: list[Chunk] = []
    for round_ in range(per_page):
        for p in pages:
            if len(picked) < n and len(by_page[p]) > round_:
                picked.append(by_page[p][round_])
    return picked


def changed_pairs(a: list[Chunk], b: list[Chunk], seed: int = 0) -> list[tuple[Chunk, Chunk]]:
    """(old chunk, closest new chunk) where the old text did not survive into B unchanged.

    Changed pages pair within the same page; removed pages pair with the closest chunk anywhere in B
    (e.g. the removed Terraform page with the page that now recommends Azure Verified Modules).
    """
    d = snapshots.diff(snapshots.load_manifest("A"), snapshots.load_manifest("B"))
    b_by_page: dict[str, list[Chunk]] = defaultdict(list)
    for c in b:
        b_by_page[c.path].append(c)
    b_text = page_texts(b)
    pairs = []
    for old in a:
        if not _usable(old) or old.path in d["unchanged"] or old.path in d["added"]:
            continue
        if old.path in d["changed"]:
            survived = jaccard(old.text, b_text.get(old.path, ""))
            pool = b_by_page[old.path]
        else:  # removed page
            survived = 0.0
            pool = b
        best = max(pool, key=lambda c: jaccard(old.text, c.text), default=None)
        if best is None:
            continue
        sim = jaccard(old.text, best.text)
        floor = 0.15 if old.path in d["changed"] else 0.25  # a removed page needs a clearly related successor
        if floor <= sim <= 0.75 and survived < 0.9:  # related, but not the same text
            pairs.append((old, best))
    rng = random.Random(seed)
    rng.shuffle(pairs)
    # at most two pairs per old page, so one heavily edited page does not dominate
    seen: Counter = Counter()
    spread = []
    for old, new in pairs:
        if seen[old.path] < 2:
            spread.append((old, new))
            seen[old.path] += 1
    return spread


# ---------- drafting ----------


def parse_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1])


def draft(prompt: str, max_tokens: int = 2500) -> tuple[dict, str]:
    """Ask the drafter; its named backup only if the drafter fails after its own retries.

    A reply already cached from either drafter is reused, so a re-run costs nothing; set
    GOLDEN_PRIMARY_ONLY=1 to re-draft backup-written items with the primary once it is healthy.
    """
    messages = [{"role": "user", "content": prompt}]
    params = {
        "temperature": 0.4,
        "max_tokens": max_tokens,
        "extra": {"response_format": {"type": "json_object"}},
    }
    names = (
        (SETTINGS["drafter"],)
        if os.getenv("GOLDEN_PRIMARY_ONLY")
        else (SETTINGS["drafter"], SETTINGS["drafter_backup"])
    )
    for name in names:
        hit = llm.lookup(name, messages, **params)
        if hit is not None:
            try:
                return parse_json(hit.text), name
            except ValueError:
                pass
    for name in names:
        try:
            reply = llm.complete(
                name,
                [{"role": "user", "content": prompt}],
                temperature=0.4,
                max_tokens=max_tokens,
                extra={"response_format": {"type": "json_object"}},
                max_attempts=2,  # an overloaded or hanging drafter hands over to its backup within about 2 minutes
                timeout=60,
            )
            return parse_json(reply.text), name
        except Exception as err:  # noqa: BLE001 - outage or bad JSON: try the backup, then give up
            last = err
    raise RuntimeError(f"both drafters failed: {last}")


def _template(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text()


def draft_normal(passages: list[Chunk], batch: int = 3) -> list[dict]:
    template, out = _template("golden_normal_v1"), []
    for i in range(0, len(passages), batch):
        group = passages[i : i + batch]
        block = "\n\n".join(f"P{k + 1} ({c.title} > {c.section}):\n{c.text}" for k, c in enumerate(group))
        try:
            data, by = draft(template.replace("{passages}", block))
        except RuntimeError as err:
            print(f"normal batch {i // batch}: {err}")
            continue
        for item in data.get("items", []):
            k = int(re.sub(r"\D", "", str(item.get("passage", "0"))) or 0) - 1
            if 0 <= k < len(group) and not item.get("skip"):
                out.append({**item, "slice": "normal", "source": group[k].to_dict(), "drafted_by": by})
    return out


def draft_changed(pairs: list[tuple[Chunk, Chunk]]) -> list[dict]:
    template, out = _template(CHANGED_PROMPT), []
    for i, (old, new) in enumerate(pairs):
        prompt = (
            template.replace("{old_title}", old.title)
            .replace("{old_section}", old.section)
            .replace("{old_text}", old.text)
            .replace("{new_title}", new.title)
            .replace("{new_section}", new.section)
            .replace("{new_text}", new.text)
        )
        try:
            data, by = draft(prompt, max_tokens=1500)
        except RuntimeError as err:
            print(f"changed pair {i}: {err}")
            continue
        if not data.get("skip") and data.get("question"):
            out.append(
                {
                    **data,
                    "slice": "changed",
                    "source": old.to_dict(),
                    "source_b": new.to_dict(),
                    "drafted_by": by,
                }
            )
    return out


def draft_out_of_scope(titles: list[str], n: int) -> list[dict]:
    each = -(-n // 3)
    prompt = (
        _template("golden_oos_v1")
        .replace("{titles}", "\n".join(f"- {t}" for t in titles))
        .replace("{n_each}", str(each))
        .replace("{n}", str(each * 3))
    )
    for attempt in range(4):  # one call: worth waiting for a busy provider
        try:
            data, by = draft(prompt, max_tokens=4000)
            break
        except RuntimeError:
            if attempt == 3:
                raise
            time.sleep(60)
    return [{**item, "slice": "out_of_scope", "drafted_by": by} for item in data.get("items", [])]


def draft_all(only: tuple[str, ...] = ("normal", "changed", "out_of_scope")) -> dict:
    """Draft the named slices; other slices keep their drafts (so owner-checked items stay put)."""
    sizes, seed = SETTINGS["sizes"], SETTINGS["seed"]
    if LOCKED.exists():
        raise ValueError("Existing review locks are active. Use the changed import commands instead.")
    a, b = chunk_snapshot("A"), chunk_snapshot("B")
    drafts = json.loads(DRAFTS.read_text()) if DRAFTS.exists() else {}
    if "normal" in only:
        passages = pick_passages(a, SETTINGS["passages_normal"], seed=seed)  # a longer list keeps the prefix
        drafts["normal"] = draft_normal(passages)
    if "changed" in only:
        drafts["changed"] = draft_changed(changed_pairs(a, b, seed=seed)[: SETTINGS["pairs_changed"]])
    if "out_of_scope" in only:
        titles = sorted({c.title for c in a})
        drafts["out_of_scope"] = draft_out_of_scope(titles, round(sizes["out_of_scope"] * 1.35))
    DRAFTS.parent.mkdir(parents=True, exist_ok=True)
    DRAFTS.write_text(json.dumps(drafts, indent=1, ensure_ascii=False))
    return {k: len(v) for k, v in drafts.items()}


def import_changed(paths: list[str], drafter: str) -> dict:
    """Replace the changed-slice drafts with drafts written outside this tool (one JSON list per file).

    Each draft names its pair by index into changed_pairs(); the old drafts are kept under
    "changed_superseded" so the record shows what was replaced and why.
    """
    a, b = chunk_snapshot("A"), chunk_snapshot("B")
    pairs = changed_pairs(a, b, seed=SETTINGS["seed"])[: SETTINGS["pairs_changed"]]
    drafts = json.loads(DRAFTS.read_text())
    if drafts.get("changed") and "changed_superseded" not in drafts:
        drafts["changed_superseded"] = drafts["changed"]
    items = []
    for path in paths:
        for d in json.loads(Path(path).read_text()):
            old, new = pairs[d.pop("pair")]
            items.append(
                {
                    **d,
                    "slice": "changed",
                    "source": old.to_dict(),
                    "source_b": new.to_dict(),
                    "drafted_by": drafter,
                    "prompt": CHANGED_PROMPT,
                }
            )
    drafts["changed"] = items
    DRAFTS.write_text(json.dumps(drafts, indent=1, ensure_ascii=False))
    return {"pairs": len(pairs), "imported": len(items)}


def _best_chunk(chunks: list[Chunk], facts: list[str]) -> Chunk | None:
    scored = [(sum(fact_in(f, c.text) for f in facts), c) for c in chunks]
    best = max(scored, key=lambda x: x[0], default=(0, None))
    return best[1] if best[0] else None


def import_changed_pages(paths: list[str], drafter: str) -> dict:
    """Add changed-slice drafts written from page-level diffs (each names its page `path`).

    The source chunks are the chunk of that page in A holding the old key facts and the chunk in B
    holding the new ones, so the usual checks apply unchanged. Appends; run after import_changed.
    """
    a_pages: dict[str, list[Chunk]] = defaultdict(list)
    b_pages: dict[str, list[Chunk]] = defaultdict(list)
    for c in chunk_snapshot("A"):
        a_pages[c.path].append(c)
    for c in chunk_snapshot("B"):
        b_pages[c.path].append(c)
    drafts = json.loads(DRAFTS.read_text())
    added, unplaced = 0, 0
    for path in paths:
        for d in json.loads(Path(path).read_text()):
            page = d.pop("path")
            old = _best_chunk(a_pages[page], d.get("key_facts_old") or [])
            new = _best_chunk(b_pages[d.pop("new_path", page)], d.get("key_facts_new") or [])
            if old is None or new is None:
                unplaced += 1
                continue
            drafts["changed"].append(
                {
                    **d,
                    "slice": "changed",
                    "source": old.to_dict(),
                    "source_b": new.to_dict(),
                    "drafted_by": drafter,
                    "prompt": CHANGED_PROMPT + " (page diff)",
                }
            )
            added += 1
    DRAFTS.write_text(json.dumps(drafts, indent=1, ensure_ascii=False))
    return {"added": added, "unplaced": unplaced, "changed_drafts": len(drafts["changed"])}


# ---------- automatic checks ----------


def check(item: dict) -> list[str]:
    """Reasons to drop a draft; empty means it passes. Each rule is cheap and explainable."""
    problems = []
    q = item.get("question", "")
    if not 4 <= len(q.split()) <= 40:
        problems.append("question length")
    if item["slice"] == "normal":
        src = item["source"]["text"]
        facts = item.get("key_facts") or []
        if not facts or len(facts) > 4:
            problems.append("number of key facts")
        if any(len(alt.split()) > 6 for f in facts for alt in f.split("|")):
            problems.append("key fact too long")
        if any(not fact_in(f, src) for f in facts):
            problems.append("key fact not in passage")
        if longest_shared_run(q, src) > 5:
            problems.append("question copies passage")
        if not item.get("reference_answer"):
            problems.append("no reference answer")
    elif item["slice"] == "changed":
        old, new = item["source"]["text"], item["source_b"]["text"]
        fo, fn = item.get("key_facts_old") or [], item.get("key_facts_new") or []
        if not fo or not fn:
            problems.append("missing key facts")
        if any(len(alt.split()) > 6 for f in fo + fn for alt in f.split("|")):
            problems.append("key fact too long")
        if any(not fact_in(f, old) for f in fo):
            problems.append("old key fact not in old passage")
        if any(not fact_in(f, new) for f in fn):
            problems.append("new key fact not in new passage")
        if any(fact_in(f, new) for f in fo):
            problems.append("old key fact also in the new passage")
        if any(fact_in(f, old) for f in fn):
            problems.append("new key fact also in the old passage")
        if VERSION_HINT.search(q):
            problems.append("question hints at the version")
        if max(longest_shared_run(q, old), longest_shared_run(q, new)) > 5:
            problems.append("question copies passage")
    elif item.get("kind") not in ("off_domain", "adjacent", "near_miss"):
        problems.append("unknown out-of-scope kind")
    return problems


def dedupe(items: list[dict], embed, threshold: float = 0.92) -> list[dict]:
    """Drop near-duplicate questions (cosine on normalised embeddings), keeping the first."""
    if not items:
        return items
    vecs = embed([i["question"] for i in items])
    kept, kept_vecs = [], []
    for item, v in zip(items, vecs, strict=True):
        if all(float(v @ k) < threshold for k in kept_vecs):
            kept.append(item)
            kept_vecs.append(v)
        else:
            item.setdefault("problems", []).append("near-duplicate")
    return kept


def still_true_in_b(item: dict, b_pages: dict[str, str]) -> bool | None:
    """For a normal question: does B still contain every key fact on the same page?"""
    text = b_pages.get(item["source"]["path"])
    if text is None:
        return False
    return all(fact_in(f, text) for f in item["key_facts"])


def _clean(item: dict, number: int) -> dict:
    prefix = {"normal": "n", "changed": "c", "out_of_scope": "o"}[item["slice"]]
    base = {"id": f"{prefix}-{number:03d}", "slice": item["slice"], "question": item["question"].strip()}
    if item["slice"] == "normal":
        s = item["source"]
        return {
            **base,
            "answerable": True,
            "reference_answer": item["reference_answer"],
            "key_facts": item["key_facts"],
            "type": item.get("type"),
            "source": {"path": s["path"], "chunk": s["id"], "title": s["title"], "section": s["section"]},
            "still_true_in_b": item.get("still_true_in_b"),
            "drafted_by": item["drafted_by"],
        }
    if item["slice"] == "changed":
        s, sb = item["source"], item["source_b"]
        return {
            **base,
            "answerable": True,
            "reference_answer": item["answer_old"],
            "key_facts": item["key_facts_old"],
            "reference_answer_b": item["answer_new"],
            "key_facts_b": item["key_facts_new"],
            **({"edited_by": item["edited_by"]} if "edited_by" in item else {}),
            "change_kind": item.get("change_kind"),
            "what_changes_for_an_engineer": item.get("what_an_engineer_does_differently"),
            "source": {"path": s["path"], "chunk": s["id"], "title": s["title"], "section": s["section"]},
            "source_b": {
                "path": sb["path"],
                "chunk": sb["id"],
                "title": sb["title"],
                "section": sb["section"],
            },
            "drafted_by": item["drafted_by"],
        }
    return {
        **base,
        "answerable": False,
        "kind": item["kind"],
        "why_not_covered": item.get("why_not_covered"),
        "drafted_by": item["drafted_by"],
    }


def build(embed) -> dict:
    """Checks, dedupe and stratified selection from drafts.json → candidates.json (before human check)."""
    drafts = json.loads(DRAFTS.read_text())
    sizes = SETTINGS["sizes"]
    b_pages = page_texts(chunk_snapshot("B"))
    report = {"drafted": {}, "dropped": {}, "selected": {}}
    locked = json.loads(LOCKED.read_text())["items"] if LOCKED.exists() else []
    locked_slices = {i["slice"] for i in locked}
    if locked_slices == set(sizes):
        # Preserve the original selection report and review order after both rounds.
        existing = load_candidates(CANDIDATES)
        if existing["items"] != locked or existing["settings"] != SETTINGS:
            raise ValueError("Locked candidates or settings changed. Review before rebuilding.")
        human_sample(locked)
        return existing["report"]
    selected = list(locked)
    for name in sorted(locked_slices):
        report["selected"][name] = sum(i["slice"] == name for i in locked)
    for name, items in drafts.items():
        if name not in sizes or name in locked_slices:
            continue  # changed_superseded is kept for the record; locked slices are already chosen
        report["drafted"][name] = len(items)
        for item in items:
            item["problems"] = check(item)
        passing = dedupe([i for i in items if not i["problems"]], embed)
        reasons = Counter(p for i in items for p in i.get("problems", []))
        report["dropped"][name] = dict(reasons)
        if name == "normal":
            for item in passing:
                item["still_true_in_b"] = still_true_in_b(item, b_pages)
            chosen = _spread(
                passing, sizes["normal"], key=lambda i: i["source"]["path"], rng=_slice_rng(name)
            )
        elif name == "out_of_scope":
            chosen = _spread(passing, sizes["out_of_scope"], key=lambda i: i["kind"], rng=_slice_rng(name))
        else:
            chosen = _spread(
                passing, sizes["changed"], key=lambda i: i["source"]["path"], rng=_slice_rng(name)
            )
        report["selected"][name] = len(chosen)
        selected.extend(_clean(item, n + 1) for n, item in enumerate(chosen))
    sample = human_sample(selected)
    out = {
        "status": "candidates: waiting for the owner's check",
        "created": date.today().isoformat(),
        "settings": SETTINGS,
        "prompts": ["golden_normal_v1", CHANGED_PROMPT, "golden_oos_v1"],
        "report": report,
        "human_check_ids": [i["id"] for i in sample],
        "items": selected,
    }
    CANDIDATES.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return report


def page_texts(chunks: list[Chunk]) -> dict[str, str]:
    pages: dict[str, list[str]] = defaultdict(list)
    for c in chunks:
        pages[c.path].append(c.text)
    return {p: " ".join(t) for p, t in pages.items()}


def _spread(items: list[dict], n: int, key, rng: random.Random) -> list[dict]:
    """Round-robin over groups (pages, or kinds) so no group dominates; stable for a given seed."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        groups[key(item)].append(item)
    order = sorted(groups)
    rng.shuffle(order)
    chosen, round_ = [], 0
    while len(chosen) < n and any(len(groups[g]) > round_ for g in order):
        for g in order:
            if len(chosen) < n and len(groups[g]) > round_:
                chosen.append(groups[g][round_])
        round_ += 1
    return chosen


def _slice_rng(name: str, salt: int = 0) -> random.Random:
    """One random stream per slice, so re-drafting one slice never reshuffles another (bug found 2026-12-19)."""
    return random.Random(f"{SETTINGS['seed']}:{name}:{salt}")


def human_sample(items: list[dict]) -> list[dict]:
    """Already-checked ids (data/golden/human-check.json) stay; other slices are sampled per slice."""
    done = set()
    path = GOLDEN / "human-check.json"
    if path.exists():
        done = {v["id"] for r in json.loads(path.read_text())["rounds"] for v in r["verdicts"]}
    by_id = {i["id"]: i for i in items}
    if done:
        locked = {i["id"]: i for i in json.loads(LOCKED.read_text())["items"]}
        for qid in done:
            if qid not in locked or locked[qid] != by_id.get(qid):
                raise ValueError(f"Reviewed question {qid} missing or changed. Restore its locked version.")
    sample = [by_id[i] for i in sorted(done)]
    for name, n in SETTINGS["human_check"].items():
        n = max(0, n - sum(i["slice"] == name for i in sample))
        pool = [i for i in items if i["slice"] == name and i["id"] not in done]
        sample.extend(_slice_rng(name, 1).sample(pool, min(n, len(pool))))
    return sample


def load_candidates(path: Path = CANDIDATES) -> dict:
    return json.loads(path.read_text())


def audit(candidates: dict) -> dict:
    """Score references as answers. Missing strings flag possible grading errors, not wrong answers."""
    rows = candidates["items"]
    report = {"selection": candidates["report"], "review_count": len(candidates["human_check_ids"])}
    for name, suffix in (("normal", ""), ("changed", ""), ("changed", "_b")):
        subset = [i for i in rows if i["slice"] == name]
        misses = {}
        scores = []
        for item in subset:
            facts = item["key_facts" + suffix]
            hits = metrics.fact_hits(item["reference_answer" + suffix], facts)
            scores.append(sum(hits) / len(hits))
            if not all(hits):
                misses[item["id"]] = [f for f, h in zip(facts, hits, strict=True) if not h]
        report[name + (suffix or "_a")] = {
            "n": len(subset),
            "partial_or_zero": len(misses),
            "mean_reference_coverage": round(sum(scores) / len(scores), 4) if scores else None,
            "missing_phrases": misses,
        }
    flagged = [i["id"] for i in rows if i["slice"] == "normal" and not i["still_true_in_b"]]
    report["normal_needs_b_check"] = {"n": len(flagged), "ids": flagged}
    return report
