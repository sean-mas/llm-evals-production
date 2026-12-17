# CLAUDE.md

Production-style RAG assistant for the Azure landing zone docs, evaluated part by part while docs, users, config, model and grader drift (repo `sean-mas/llm-evals-production`, private until the owner says otherwise). Own package in `src/llm_evals/`. Portfolio project, not a course assignment: it shows how the owner evaluates and troubleshoots production AI systems.

Precedence: the owner's words in the current session > this file > `~/.claude/CLAUDE.md`.

## Commands

| What | Command |
|---|---|
| Install | `uv sync` |
| Tests (fast: committed corpus only, no models, no keys, no Docker) | `uv run pytest` |
| Lint and format | `uv run ruff format . && uv run ruff check .` |
| Show paths, snapshots and which secrets are set | `uv run evals config` |
| Re-extract docs snapshots A and B into `data/docs/` | `uv run evals snapshot` |
| Start the stack (Langfuse, Qdrant) | `docker compose up -d` |
| Stop the stack | `docker compose down` (add `-v` to wipe traces) |

## Ports

| Service | Host port | Note |
|---|---|---|
| Langfuse UI | 3100 | 3000 is taken by course containers; login from `.env` (`LANGFUSE_INIT_USER_*`) |
| MinIO (Langfuse uploads) | 9190 | |
| Qdrant | 6333 | |
| Postgres, ClickHouse, Redis | none | internal Docker network only |

## When you are...

| When you are... | Rule | Open |
|---|---|---|
| starting a milestone | Read `docs/adlc/intent.md` and `plan.md`; one PR per milestone, squash-merged after CI is green | `docs/adlc/` |
| touching `data/docs/` | Only through `evals snapshot`; commits are pinned in `data/snapshots.json`; tests check the manifests | `src/llm_evals/snapshots.py` |
| adding a CLI command or workflow | Add it to this file in the same PR; `tests/test_claude_md.py` fails otherwise | this file |
| calling a model API | Free tiers only; cache every call; never print keys; judge must be a different family from the generator | `.env.example` |
| writing a number into README, docs or slides | It must come from run files in `reports/`; never typed by hand | `reports/` |
| making a choice with an alternative | Record choice, why, and what was not picked | `docs/decisions.md` |
| using the docs | Public Microsoft docs only (CC BY 4.0, credit in `NOTICE.md`); never internal material from the owner's past jobs; not branded as Microsoft's | `NOTICE.md` |
| doing anything public (visibility, posting) | Ask the owner first | — |

## Workflows

| File | When | What |
|---|---|---|
| `ci.yml` | every push to main and every PR | `uv sync --locked`, ruff, pytest, CLI starts, compose file valid |

Conventions: `checkout@v6`, `setup-uv@v7` with uv 0.13.5, `permissions` and `timeout-minutes` on every job.

## Working rules

- Never commit `.env`, `data/raw/`, `artifacts/` or `storage/`.
- Squash-merge PRs so `main` stays one commit per change. The owner reviews results, not PRs.
- Every run, decision and surprise goes into `docs/adlc/log.md`.

## Status

- 2026-12-17: M0 in progress: repo, corpus (A: 122 pages, B: 101 pages), Langfuse stack, ADLC docs.
- Next: M1 (the assistant itself) and the model bake-off.
- Open: owner's Gemini API key (needed for the bake-off).
