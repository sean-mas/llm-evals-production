# Spec

What gets built and the contract each part keeps. Read with [`intent.md`](intent.md); milestones are in [`plan.md`](plan.md).

## System under test

```
question → API → hybrid search (BM25 + vector) → reranker (top 20 → 5) → evidence gate
        → prompt (versioned) → LLM (free hosted, cached) → citation check → answer + sources | "not in the docs"
every step → one Langfuse trace with scores
```

| Part | Contract | Fails like |
|---|---|---|
| Ingestion | Each chunk keeps page, section, URL, snapshot, `status` (current / superseded) | old snapshot left in the index; split command and warning; code blocks lost |
| Embedder + index | Query and index use the same embedder version | silent embedder mismatch |
| Hybrid search | Both legs return results; exact names (policy names, `Corp`) found by BM25 | one leg silently off |
| Reranker | Reorders the top 20 to the best 5 | silent fallback to raw order |
| Evidence gate | Refuses below a threshold fixed at the pre-existing default for the first baseline, subsequent tuning on separate development data only | loosened by hand |
| Prompt | One versioned template; asks for cited sources | rule dropped in an edit; context overflow |
| LLM | Pinned model name; every call cached by (prompt hash, model, params) | alias moves; silent fallback on rate limit |
| Citation check | Every cited source is in the retrieved set | loosened check |
| Grader | Checked against owner labels; pinned | swapped judge with new habits |

## Data

- **Docs:** `data/docs/A` (commit `e06616c02`, 2024-08-30) and `data/docs/B` (commit `0b1ab7ca7`, 2026-12-16), extracted by `evals snapshot`, with a manifest of page hashes. Between them: 27 pages removed, 6 added, 93 changed, including the Terraform deployment page (removed when AVM became the default) and Azure AD → Microsoft Entra renames.
- **Golden set (M2):** 180 questions: 120 normal (question, reference answer, key facts, source page from snapshot A), 30 changed (answer differs between A and B, both answers kept), 30 out of scope. Gemini family for normal and refusal, Claude with recorded edits for changed. Owner checked the sample and every changed item. See the [audit](../../reports/golden-audit.json) and versioned scoring overlay. Owner decision 2026-12-18 (was about 150 + 30 + 40).
- **Traffic (M5):** weekly streams from templates with known answers.

## Evaluation (by box)

| Box | Offline check | Online signal (no labels) |
|---|---|---|
| Retriever | recall@5, MRR, context precision, superseded-page hits, refusal accuracy | top-score distribution, refusal rate, query drift (Evidently) |
| Generator | faithfulness per claim (judge), citation validity, uses current version | citation-reject rate, superseded citations |
| Answer | key facts, refusal correctness; ROUGE and embedding similarity as diagnostics | judge pass rate on a weekly sample |
| Model | everyday-instruction set, old vs new model | model name and fallback rate in traces |
| Grader | agreement, false pass, false fail on owner labels; order and length probes | judge pass rate jump with no system change |

Statistics: paired bootstrap between system versions on the same golden-set version; power check sets set sizes.

## Run files

One JSON per run in `reports/runs/`: git SHA, snapshot, config, model names, golden-set hash, and per question the retrieved chunks, prompt hash, answer, status, scores and latency. Reports, README numbers and slides are generated from run files only.
