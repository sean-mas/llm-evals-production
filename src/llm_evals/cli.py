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
