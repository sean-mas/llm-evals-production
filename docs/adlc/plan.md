# Plan

The visual version is [`plan.html`](plan.html). Each milestone is one PR, squash-merged after green CI. **Gates** need the owner's sign-off before the next milestone starts.

| # | Milestone | Days | Owner checkpoint |
|---|---|---:|---|
| M0 | Repo, CLAUDE.md, CI, ADLC docs, docs snapshots, Docker Compose with Langfuse, licence check, quotas | 0.5 | Gemini API key in `.env` |
| M1 | Ingestion, hybrid search, reranker, gate, generator, citation check, API, traces; model bake-off (20 questions) | 1.5 | Ask it 5 landing zone questions |
| M2 | **Gate.** Golden set, refusal and version-sensitive slices, power check, launch bar, gate tolerances, predictions | 1.5 | Review the round-one sample and all changed questions; approve bars and predictions |
| M3 | Per-box suite, judge checked on owner labels, launch check (improve until it passes, log why) | 1 | Label 20 answers |
| M4 | Fault library (13 faults), detection matrix, blind drill (20 drills) | 1.5 | Optional: play 3 drills |
| M5 | Traffic simulator, six weeks into Langfuse, Evidently reports, W1–W5 postmortems, release gate in CI | 2 | Read one postmortem |
| M6 | Eval runbook, README, tool comparison, slides, fresh-clone run | 1.5 | Go before anything is public |

## Decisions taken (2026-12-17)

| Q | Decision |
|---|---|
| Repo name | `llm-evals-production` |
| System | New realistic RAG system, not the 135M fine-tuning hybrid (not shippable) |
| Docs | Azure landing zone guidance, public docs only, two snapshots |
| Generator | Chosen by bake-off: gpt-oss-120b on Groq, same model on Cloudflare as backup (2026-12-18) |
| Judge | Qwen 3.8 27B on Groq (different maker from the generator); W5 swaps it for gpt-oss-20b, same maker as the generator |
| Tools | Own checks + Evidently + Langfuse (self-hosted); Ragas as cross-check; DeepEval and Phoenix in the comparison table |
| Errors | Fault library → blind drill → six-week story |
| Human checks | Owner checks the normal and refusal sample plus every changed question and labels 20 answers |
| README | One line: inspired by an assistant built at a previous job; public docs only |
