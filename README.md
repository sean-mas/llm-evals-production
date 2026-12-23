# Production LLM evals for Azure landing zones

[![CI](https://github.com/sean-mas/llm-evals-production/actions/workflows/ci.yml/badge.svg)](https://github.com/sean-mas/llm-evals-production/actions/workflows/ci.yml)

A production-style RAG assistant evaluated against two pinned versions of Microsoft’s public Azure landing zone guidance. The project follows one question from search through answer and citation, then shows how traffic drift, stale content, and component changes affect those checks.

[Launch verdict and six incident results](docs/results.md) · [Presentation](docs/presentation.pdf) · [Speaker notes](docs/presentation-notes.md) · [Reproduction runbook](docs/runbook.md) · [Project status](docs/status.md) · [Pre-registered launch rules](docs/adlc/gate.md)

## Three decisions the evals changed

| What the eval showed | What I did |
|---|---|
| The phrase scorer missed correct paraphrases and blocked the launch check. | Validated a fact-by-fact scorer on separate examples and rescored the same saved answers. Both scorecards remain available. |
| After a documentation refresh, the assistant cited superseded guidance. | Compared the same questions against mixed and current-only indexes. Removing old pages eliminated stale citations in that run. |
| A guarded prompt recovered some facts on changed guidance but weakened other answers. | Kept the baseline after comparing both versions on the same questions, with retrieval held fixed. |

Start with [one scored answer and the release decision](docs/runbook.md#walk-through-one-answer), then open the [full scorecard](docs/results.md).

## Replay the evidence

Use Python 3.13+ and uv on macOS, Linux or Windows Subsystem for Linux. The replay reads committed artifacts and needs no provider keys or Docker.

```sh
uv sync --locked
uv run evals scoring-check
uv run evals launch-decision
uv run evals version-compare report --guarded
uv run evals fault-drill
uv run evals scenario-replay
uv run evals portfolio-report
uv run pytest -q
```

Open [the results](docs/results.md) or [the presentation](docs/presentation.html). The original phrase scorecard and the later semantic rescore are both available.

## How the system works

```mermaid
flowchart LR
    A[Pinned Microsoft docs] --> B[Chunk and index]
    Q[User question] --> C[BM25 and vector search]
    B --> C
    C --> D[Rerank and evidence gate]
    D --> E[Generate cited answer or refuse]
    E --> F[Check citation IDs]
    C --> G[Page recall]
    D --> H[Refusal behavior]
    E --> I[Fact coverage and claim support]
    F --> J[Trace and release decision]
    G --> J
    H --> J
    I --> J
```

The claim-support audit checks whether the sources support what the model said. Fact coverage checks whether the answer includes what the question required. The grader and the scored answers have separate validation artifacts.

## Run the assistant and monitoring locally

```sh
cp .env.example .env
# Add the approved provider keys to .env for live generation.
docker compose up -d
uv run evals ask "Which management groups sit under Platform?"
uv run evals scenario-replay --trace
uv run --extra monitoring evals scenario-replay --evidently
```

Langfuse is available on [localhost:3200](http://localhost:3200). The optional Evidently command writes an HTML traffic-drift report to `reports/traffic-drift.html`. See the [runbook](docs/runbook.md) for replay, provider requirements and release-gate inputs.

## Portfolio context

This project builds on [self-monitoring-model](https://github.com/sean-mas/self-monitoring-model), which tracks drift for a conventional model, and [RAG vs LoRA fine-tuning](https://github.com/sean-mas/rag-vs-lora-fine-tuning), which compares model and retrieval changes. Here the focus is diagnosing a RAG system in operation and backing a release decision with evidence.

Inspired by a landing zone assistant I built at a previous job. This project uses public documentation and simulated traffic. Microsoft documentation attribution and the project’s relationship to Microsoft are recorded in [NOTICE.md](NOTICE.md).

## Limitations

- Traffic is a replay with altered proportions. The 20 fault drills are scripted single-fault checks.
- Human review covers a sample of the dataset and answer verdicts. Full claim-support and fact-coverage scores use a model grader. The small confirmation set gives limited evidence about errors in other domains.
- A release review found errors in some changed-document references. The baseline decision held in a [sensitivity check](docs/results.md#reference-quality-audit) that excluded those cases from both versions.
- Page recall can overstate useful evidence. Exact phrase coverage can miss equivalent answers. Model-based coverage can still misread scope or conflicting guidance.
- Small development slices show direction. They do not support strong claims about production reliability.
- The two document snapshots are historical. Treat live Azure design decisions as a separate task using up-to-date guidance.
