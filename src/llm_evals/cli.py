"""Command line: `evals <command>`. Every command is listed in CLAUDE.md (a test checks it)."""

import json

import click

from llm_evals import config, system_config
from llm_evals import snapshots as snaps


@click.group()
def main() -> None:
    """Evaluate a production-style RAG assistant part by part while things change."""


@main.command("config")
def show_config() -> None:
    """Show paths, docs snapshots and which secrets are set (never their values)."""
    click.echo(f"root: {config.ROOT}")
    for name, snap in config.snapshots()["snapshots"].items():
        click.echo(f"snapshot {name}: {snap['commit']} ({snap['date']})")
    for name, is_set in config.secret_status().items():
        click.echo(f"{name}: {'set' if is_set else 'missing'}")


@main.command("snapshot")
@click.argument("names", nargs=-1)
def snapshot(names: tuple[str, ...]) -> None:
    """Extract docs snapshots (default: A and B) into data/docs/ and print what changed."""
    names = names or ("A", "B")
    manifests = {}
    for name in names:
        manifests[name] = snaps.extract(name)
        words = sum(p["words"] for p in manifests[name]["pages"])
        click.echo(f"snapshot {name}: {len(manifests[name]['pages'])} pages, {words:,} words")
    if {"A", "B"} <= manifests.keys():
        changes = snaps.diff(manifests["A"], manifests["B"])
        click.echo(json.dumps({k: len(v) for k, v in changes.items()}))


def _assistant(override: dict | None = None, traces: bool = True):
    from llm_evals import system_config
    from llm_evals.assistant import Assistant
    from llm_evals.retrieval import Encoders, Index
    from llm_evals.tracing import Tracer

    cfg = system_config.load(override)
    encoders = Encoders.load(cfg["embedder"]["model"], cfg["reranker"]["model"])
    return Assistant(cfg, Index(cfg, encoders), Tracer(enabled=traces))


@main.command("index")
def index() -> None:
    """Chunk the configured snapshots, embed them and load them into Qdrant (cached)."""
    a = _assistant(traces=False)
    sizes = [len(c.text.split()) for c in a.index.chunks]
    click.echo(
        f"{len(sizes)} chunks from snapshots {a.config['docs']['snapshots']} "
        f"(median {sorted(sizes)[len(sizes) // 2]} words) in collection {a.index.collection}"
    )


@main.command("ask")
@click.argument("question")
@click.option("--model", help="Override the generator, e.g. groq:openai/gpt-oss-20b")
@click.option("--json", "as_json", is_flag=True, help="Print the full answer record")
def ask(question: str, model: str | None, as_json: bool) -> None:
    """Ask the assistant one question; the trace goes to Langfuse if it is running."""
    a = _assistant({"generator": {"model": model}} if model else None)
    answer = a.ask(question)
    a.tracer.flush()
    if as_json:
        click.echo(json.dumps(answer.to_dict(), indent=2))
        return
    click.echo(f"[{answer.status}] {answer.text}\n")
    for s in answer.sources:
        mark = "*" if s["n"] in answer.cited else " "
        click.echo(f" {mark}[S{s['n']}] {s['title']} ({s['url']})")
    gate = answer.retrieval.get("gate", {})
    click.echo(f"\ntop reranker score {gate.get('top_score')}, {answer.latency_s}s, config {answer.config}")


@main.command("serve")
@click.option("--port", default=8000)
def serve(port: int) -> None:
    """Run the HTTP API (POST /ask) on localhost."""
    import uvicorn

    uvicorn.run("llm_evals.api:app", host="127.0.0.1", port=port)


@main.command("bakeoff")
@click.argument("models", nargs=-1)
def bakeoff(models: tuple[str, ...]) -> None:
    """Run the 20-question bake-off for each model (cached) and rebuild reports/bakeoff.md."""
    from llm_evals import bakeoff as bo

    a = _assistant()
    for model in models:
        try:
            run = bo.run_model(model, a.index, a.tracer)
        except RuntimeError as err:  # missing key: report and continue with the others
            click.echo(f"{model}: skipped ({err})")
            continue
        bo.write(run)
        click.echo(f"{model}: {run['summary']}")
    a.tracer.flush()
    click.echo(bo.report())


@main.command("golden-draft")
@click.option("--only", default="normal,changed,out_of_scope", help="Comma-separated slices to (re-)draft")
def golden_draft(only: str) -> None:
    """Draft golden-set questions with the drafter model (cached) into data/golden/drafts.json."""
    from llm_evals import golden

    click.echo(golden.draft_all(tuple(only.split(","))))


@main.command("golden-import-changed")
@click.argument("files", nargs=-1, required=True)
@click.option("--drafter", default="claude:claude-opus-5-5", help="Who wrote the drafts")
def golden_import_changed(files: tuple[str, ...], drafter: str) -> None:
    """Replace changed-slice drafts with externally written ones (JSON lists naming their pair index)."""
    from llm_evals import golden

    click.echo(golden.import_changed(list(files), drafter))


@main.command("golden-import-changed-pages")
@click.argument("files", nargs=-1, required=True)
@click.option("--drafter", default="claude:claude-opus-5-5", help="Who wrote the drafts")
def golden_import_changed_pages(files: tuple[str, ...], drafter: str) -> None:
    """Add changed-slice drafts written from page-level diffs (JSON lists naming their page path)."""
    from llm_evals import golden

    click.echo(golden.import_changed_pages(list(files), drafter))


@main.command("golden-build")
def golden_build() -> None:
    """Check, dedupe and select drafts into data/golden/candidates.json, with the configured review sample."""
    from llm_evals import golden
    from llm_evals.retrieval import Encoders

    cfg = system_config.load()
    enc = Encoders.load(cfg["embedder"]["model"], cfg["reranker"]["model"])
    click.echo(json.dumps(golden.build(enc.embed), indent=1))


@main.command("golden-review-page")
@click.option("--slices", default="normal,changed,out_of_scope", help="Comma-separated slices to include")
def golden_review_page(slices: str) -> None:
    """Write the owner's check page for the sampled candidates (reports/review/golden-check.html)."""
    from llm_evals import review_page

    click.echo(review_page.write(tuple(slices.split(","))))


@main.command("golden-audit")
def golden_audit() -> None:
    """Check whether the scoring rules credit the reference answers. No model calls."""
    from llm_evals import golden

    path = config.ROOT / "reports" / "golden-audit.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(golden.audit(golden.load_candidates()), indent=2, ensure_ascii=False) + "\n")
    click.echo(path)


@main.command("scoring-check")
def scoring_check() -> None:
    """Verify the M2 lock and audit the effective scoring rules."""
    from llm_evals import scoring

    scoring.verify()
    report = scoring.report()
    (config.ROOT / "reports/scoring-v1.json").write_text(json.dumps(report, indent=2) + "\n")
    click.echo({s: report[s] for s in "AB"})
    if any(report[s]["reference_misses"] for s in "AB"):
        raise click.ClickException("Reference scoring mismatch")
