# CLAUDE.md

Production-style RAG assistant for the Azure landing zone docs, evaluated part by part while docs, users, config, model and grader drift (public repo `sean-mas/llm-evals-production`). Own package in `src/llm_evals/`. Portfolio project, not a course assignment: it shows how the owner evaluates and troubleshoots production AI systems.

Precedence: the owner's words in the current session > this file > `~/.claude/CLAUDE.md`.

## Commands

| What | Command |
|---|---|
| Install | `uv sync` |
| Tests (fast: committed corpus only, no models, no keys, no Docker) | `uv run pytest` |
| Lint and format | `uv run ruff format . && uv run ruff check .` |
| Show paths, snapshots and which secrets are set | `uv run evals config` |
| Re-extract docs snapshots A and B into `data/docs/` | `uv run evals snapshot` |
| Chunk, embed and load the configured snapshots into Qdrant (cached) | `uv run evals index` |
| Ask one question (trace goes to Langfuse; `--model groq:...` to override, `--json` for the full record) | `uv run evals ask "..."` |
| Model bake-off on `data/dev/bakeoff.json` (e.g. `groq:openai/gpt-oss-120b gemini:...`), writes `reports/bakeoff.md` | `uv run evals bakeoff MODEL...` |
| Initial drafting only, disabled when owner locks exist | `uv run evals golden-draft` |
| Replace the changed-slice drafts with drafts written outside the tool (JSON lists with a `pair` index) | `uv run evals golden-import-changed FILE...` |
| Add changed-slice drafts written from page-level diffs (JSON lists with a page `path`) | `uv run evals golden-import-changed-pages FILE...` |
| Check, dedupe and select drafts into `data/golden/candidates.json` (preserves both review rounds) | `uv run evals golden-build` |
| M3 validate semantic fact grading | `uv run evals fact-validate` |
| M3 run the untouched scorer fixture | `uv run evals fact-confirm` |
| M3 rescore the original baseline | `uv run evals fact-rescore` |
| M4 injected fault detection drill | `uv run evals fault-drill` |
| M5 rerun actual local retrieval variants | `uv run evals scenario-search` |
| M5 compare citations and answers after the document refresh | `uv run evals scenario-knowledge` |
| M5 rescore the document refresh answers by meaning (Groq free tier, cached) | `uv run evals scenario-facts` |
| M5 compare graders on the same answers | `uv run evals scenario-judge-swap` |
| M5 replay the incident scorecard | `uv run evals scenario-replay` |
| M5 compare a release candidate to a paired baseline | `uv run evals release-check REFERENCE.json CANDIDATE.json` |
| M6 regenerate results, slides, the chart and the README results block (then re-export `docs/presentation.pdf`, see runbook) | `uv run evals portfolio-report` |
| M5 generate the Evidently drift report | `uv run --extra monitoring evals scenario-replay --evidently` |
| M5 import synthetic traces into local Langfuse | `uv run evals scenario-replay --trace` |
| Compare candidate version-aware answers | `uv run evals version-compare STEP` |
| M8 wrong-refusal fixes, steps `practice`, `test`, `second_tune`, `fresh`, `launch`; `report` rebuilds both decisions offline | `uv run evals refusal-fix STEP` |
| M3 launch decision from recorded results | `uv run evals launch-decision` |
| M3 resumable full launch baseline | `uv run evals baseline-launch` |
| M3 standalone review, copy verdicts into chat | `uv run evals answer-review` |
| M3 claim support after grader validation | `uv run evals judge-launch` |
| M3 grader agreement after owner review | `uv run evals judge-check LABELS.json` |
| M3 cached owner sample on recorded evidence | `uv run evals baseline-sample` |
| M3 offline retrieval baseline | `uv run evals baseline-search` |
| Verify frozen evaluation and report corrected coverage | `uv run evals scoring-check` |
| Audit reference answers and snapshot B coverage offline | `uv run evals golden-audit` |
| Standalone review with local saving and JSON export, preserves round 1 page | `uv run evals golden-review-page --slices changed` |
| HTTP API on localhost:8000 (`POST /ask`, `GET /health`) | `uv run evals serve` |
| Start the stack (Langfuse, Qdrant) | `docker compose up -d` |
| Stop the stack | `docker compose down` (add `-v` to wipe traces) |

## Ports

| Service | Host port | Note |
|---|---|---|
| Langfuse UI | 3200 | 3000 is Grafana (course), 3100 is the capstone's Langfuse; login from `.env` (`LANGFUSE_INIT_USER_*`); app tracing uses local `LANGFUSE_HOST` |
| MinIO (Langfuse uploads) | 9190 | |
| Qdrant | 6333 | Local `QDRANT_URL` in `.env`; without it the index lives in memory (tests, CI) |
| Postgres, ClickHouse, Redis | none | internal Docker network only |

## When you are...

| When you are... | Rule | Open |
|---|---|---|
| starting a milestone | Read `docs/adlc/intent.md` and `plan.md`; one PR per milestone, squash-merged after CI is green | `docs/adlc/` |
| changing how it is evaluated (judge, run sizes) | Edit `config/evals.yaml`; the judge must stay a different family from the generator (a test checks it) | `config/evals.yaml` |
| changing how the system behaves | Edit `config/system.yaml` (the production version) or pass an override dict; never hard-code settings. Every run records the config fingerprint | `src/llm_evals/system_config.py` |
| changing the prompt | New file `prompts/answer_vN.md`, never edit an old one; switch via `prompt.version` | `prompts/` |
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
| `ci.yml` | every push to main and every PR | Locked install, ruff, pytest, keyless scorecard and release-decision replay, Compose validation |
| `release-check.yml` | manual candidate check | Pair precomputed metrics, fail on mismatch or measured regression |

Conventions: `checkout@v6`, `setup-uv@v7` with uv 0.13.5, `permissions` and `timeout-minutes` on every job.

## Working rules

- Never commit `.env`, `data/raw/`, `artifacts/` or `storage/`.
- Squash-merge PRs so `main` stays one commit per change. The owner reviews results, not PRs.
- Every run, decision and surprise goes into `docs/adlc/log.md`.

## Status

- M0 and M1 merged. Groq gpt-oss-120b answers, Qwen judges. Cloudflare is the backup host.
- M2 merged. Both review rounds saved in `data/golden/human-check.json`. Candidate rows locked.
- M3 baseline and claim audit complete. The phrase gate blocked launch. The completed semantic rescore clears the v2 evaluation gate.
- M4 and M5 replay evidence is recorded. Use `docs/runbook.md` to reproduce it and `docs/results.md` for current results.
- W2 is rescored by meaning (`m5-knowledge-facts.json`). W4 still uses exact phrases.
- The version-aware prompt comparison retains the baseline. The paired fact comparison and changed-document claim audit are complete. The overall candidate claim audit is complete.
- M8 wrong refusals: two fixes tested on unseen questions and rejected by the rule in `docs/adlc/refusal-fix.md`. Production is unchanged. `gate.second_look` exists in the code and is off.
