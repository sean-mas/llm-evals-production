"""Command line: `evals <command>`. Every command is listed in CLAUDE.md (a test checks it)."""

import json
from subprocess import CalledProcessError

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
    known = config.snapshots()["snapshots"]
    unknown = [name for name in names if name not in known]
    if unknown:
        raise click.ClickException(f"Unknown snapshot {unknown[0]}")
    manifests = {}
    for name in names:
        try:
            manifests[name] = snaps.extract(name)
        except CalledProcessError as exc:
            raise click.ClickException(
                f"Could not read the upstream files for snapshot {name}. Its checked-in corpus is still usable."
            ) from exc
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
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


@main.command("baseline-search")
def baseline_search() -> None:
    """Run the pinned retriever on snapshot A without hosted model calls."""
    from llm_evals import baseline

    click.echo(baseline.search())


@main.command("baseline-sample")
def baseline_sample() -> None:
    """Generate the M3 owner sample with the configured cached free providers."""
    from llm_evals import baseline

    baseline.answers()


@main.command("answer-review")
def answer_review() -> None:
    """Create a local blind, exportable answer review."""
    from llm_evals import answer_review as page

    click.echo(page.write())


@main.command("judge-check")
@click.argument("labels", type=click.File("r"))
def judge_check(labels) -> None:
    """Compare the independent judge to exported owner decisions."""
    from llm_evals import grader

    click.echo(grader.validate(json.load(labels)))


@main.command("baseline-launch")
def baseline_launch() -> None:
    """Resume the full M3 baseline and report rules-based launch metrics."""
    from llm_evals import baseline

    click.echo(baseline.answers(full=True))


@main.command("judge-launch")
def judge_launch() -> None:
    """Score claim support on the completed baseline using the validated judge."""
    from llm_evals import grader

    click.echo(grader.launch_faithfulness())


@main.command("launch-decision")
def launch_decision() -> None:
    """Summarize M3 launch checks from the existing run files."""
    from llm_evals import launch_report

    click.echo(json.dumps(launch_report.report(), indent=2))


@main.command("fact-validate")
def fact_validate() -> None:
    """Check the separate versioned fact scorer against held-out examples."""
    from llm_evals import fact_eval

    result = fact_eval.validate()
    click.echo(result)
    if not result["passes"]:
        raise click.ClickException("Fact scorer did not pass validation")


@main.command("fact-rescore")
def fact_rescore() -> None:
    """Apply the validated fact scorer to the saved launch answers."""
    from llm_evals import fact_eval

    click.echo(fact_eval.score_launch())


@main.command("fault-drill")
def fault_drill() -> None:
    """Replay the scripted fault library and blind component classifier."""
    from llm_evals import faults

    result = faults.run()
    click.echo({key: result[key] for key in ("correct", "total", "false_alarms")})


@main.command("scenario-search")
@click.option("--knowledge-only", is_flag=True)
def scenario_search(knowledge_only: bool) -> None:
    """Run the local search variants for the documentation and ranking incidents."""
    from llm_evals import scenario

    scenario.search(knowledge_only)


@main.command("scenario-replay")
@click.option("--trace", is_flag=True, help="Export replayed traffic to the configured local Langfuse.")
@click.option("--evidently", is_flag=True, help="Build the local Evidently comparison (monitoring extra).")
def scenario_replay(trace: bool, evidently: bool) -> None:
    """Rebuild the six-week incident report from recorded runs."""
    from llm_evals import scenario

    report = scenario.run()
    if trace:
        scenario.export_traces(report)
    if evidently:
        click.echo(scenario.evidently_report(report))
    click.echo(list(report["weeks"]))


@main.command("scenario-judge-swap")
def scenario_judge_swap() -> None:
    """Measure the planned grader swap on the same 20 reviewed answers."""
    from llm_evals import scenario

    click.echo(scenario.judge_swap())


@main.command("scenario-knowledge")
def scenario_knowledge() -> None:
    """Compare real answers and stale citations on the mixed and current-only indexes."""
    from llm_evals import scenario

    click.echo(scenario.knowledge_answers())


@main.command("scenario-facts")
def scenario_facts() -> None:
    """Rescore the saved document-refresh answers by meaning with the validated fact scorer."""
    from llm_evals import scenario

    click.echo(scenario.knowledge_facts())


@main.command("portfolio-report")
def portfolio_report() -> None:
    """Build the portfolio results and slide deck from recorded runs."""
    from llm_evals import portfolio

    click.echo(portfolio.build())


@main.command("release-check")
@click.argument("reference", type=click.File("r"))
@click.argument("candidate", type=click.File("r"))
def release_check(reference, candidate) -> None:
    """Compare precomputed per-case release metrics and exit nonzero when blocked."""
    from llm_evals import release

    try:
        result = release.compare(json.load(reference), json.load(candidate))
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps(result, indent=2))
    if result["blocked"]:
        raise click.ClickException("Release gate blocked this candidate")


@main.command("fact-confirm")
def fact_confirm() -> None:
    """Run the untouched fact fixture after the scorer was frozen."""
    from llm_evals import baseline, fact_eval

    fixture = config.DATA / "dev/fact-scorer-unseen.json"
    cases = json.loads(fixture.read_text())
    scorer = fact_eval.settings()
    verified = json.loads(fact_eval.VALIDATED.read_text())
    if scorer != verified["scorer"] or not verified.get("summary", {}).get("passes"):
        raise click.ClickException("Run the scorer validation before independent confirmation")
    rows = list(fact_eval.evaluate(cases, scorer["model"]))
    pairs = [
        (expected, actual)
        for case, row in zip(cases, rows, strict=True)
        for expected, actual in zip(case["expected"], row["codes"], strict=True)
    ]
    summary = {
        "facts": len(pairs),
        "correct": sum(a == b for a, b in pairs),
        "false_credit": sum(a != "P" and b == "P" for a, b in pairs),
    }
    baseline.write(
        baseline.RUNS / "fact-v2-unseen.json",
        {"scorer": scorer, "fixture_sha256": fact_eval.sha(fixture), "rows": rows, "summary": summary},
    )
    click.echo(summary)


@main.command("version-compare")
@click.argument("step", type=click.Choice(["dev", "generate", "semantic", "claims", "report"]))
@click.option(
    "--guarded", is_flag=True, help="Keep baseline refusals and fall back on invalid candidate replies."
)
def version_compare(step: str, guarded: bool) -> None:
    """Test version-aware answers on the original paired evaluation."""
    from llm_evals import version_candidate

    click.echo(version_candidate.dev() if step == "dev" else getattr(version_candidate, step)(guarded))


@main.command("refusal-fix")
@click.argument("step", type=click.Choice(["practice", "test", "second_tune", "fresh", "launch", "report"]))
def refusal_fix(step: str) -> None:
    """Tune the evidence threshold on practice questions, then prove it on unseen and launch questions."""
    from llm_evals import refusal_fix as fix

    click.echo(json.dumps(getattr(fix, step)(), indent=1))
