"""Command line: `evals <command>`. Every command is listed in CLAUDE.md (a test checks it)."""

import json

import click

from llm_evals import config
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
