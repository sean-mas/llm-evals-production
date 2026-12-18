# Log

Append-only. One entry per run, decision or surprise: date, milestone, what was intended, what happened, which box moved (retriever, generator, answer, model, grader), next step.

## 2026-12-17 · M0 · repo, corpus, stack

- **Intent:** own repo, ADLC docs, a pinned docs corpus, the Langfuse stack.
- **Done:** package `llm_evals`, CLI `evals config` and `evals snapshot`, CI (tests + compose check), CLAUDE.md with a drift test.
- **Licence check:** `MicrosoftDocs/cloud-adoption-framework` is CC-BY-4.0 (GitHub API, LICENSE file); code samples MIT. Credit in `NOTICE.md`.
- **Corpus:** snapshot A (e06616c02, 2024-08-30): 122 pages, about 146k words. Snapshot B (0b1ab7ca7, 2026-12-16): 101 pages, about 126k words. 27 removed, 6 added, 93 changed, 2 unchanged.
- **Surprise:** the drift is bigger than planned. Besides the Terraform page (removed when AVM became the default), Azure AD pages were renamed to Microsoft Entra and whole sections (`enterprise-scale/`, `azure-best-practices/` naming and subscriptions pages) were removed or moved. Good for W2; the version-sensitive slice will be drawn from the diff.
- **Box moved:** none (no model yet).
- **Next:** M1.

## 2026-12-17 · M0 · stack surprises

- **Port:** 3100 was already taken by the owner's capstone Langfuse; this project's Langfuse runs on 3200.
- **Version:** the local `langfuse:4` image was an older 4.45 (pulled by that capstone). It accepted traces but rejected every score from Python SDK 5.3 ("Bad request"). Pinned this project to 4.100.0; the capstone's image is untouched.

## 2026-12-17 · M1 · the assistant and the bake-off

- **Intent:** a production-style RAG system worth evaluating, and a measured choice of generator.
- **Done:** heading-based chunking (932 chunks from snapshot A, median 133 words), hybrid search (BM25 + bge-small-en-v1.5 in Qdrant, reciprocal rank fusion), ms-marco MiniLM cross-encoder reranker (top 20 → 5), evidence gate, versioned prompt, LLM client for Gemini, Groq, Cloudflare and Ollama with a disk cache and a replay-only mode, citation check, Langfuse traces with status and superseded-citation scores, FastAPI. Every setting lives in `config/system.yaml`; changes are override dicts with a fingerprint.
- **Bake-off (rules rung, 20 dev questions, Groq models; Gemini pending the owner's key):** key facts gpt-oss-120b 0.91, Qwen 3.8 27B 0.78, gpt-oss-20b 0.78; decision accuracy 0.95 / 1.00 / 0.90; all three refused all 4 out-of-scope questions. Numbers in `reports/bakeoff.md`.
- **Surprise 1, grader bug:** the first scores were 0.78 / 0.72 / 0.69. Reading the zero-score answers showed the models write non-breaking hyphens ("application‑centric", U+2011) and my whole-word rule missed them. Fixed with text normalisation plus a test; re-scored from cache. Lesson for the README: read failing answers before trusting a metric.
- **Surprise 2, citation format:** gpt-oss cites as 【S2】, not [S2]. The citation check now accepts both, otherwise a formatting habit would count as a grounding failure.
- **Surprise 3, retriever is the bottleneck:** the page each question was written from is in the top 5 for only 11 of 16 questions, the same for every model. Misses cluster on the management-group page (one large table). Models still answered some of those from other pages. This is the retriever box, not the generator; it goes into M3's launch check.
- **Throughput:** Groq free tier is 8K tokens/minute; with ~1.4K tokens per question that is about 4 questions a minute per model.
- **Box moved:** retriever (found as the limiting part), grader (rule bug fixed).
- **Next:** Gemini in the bake-off; pick the generator; M2 golden set.

## 2026-12-18 · M1 · bake-off with Gemini

- **Intent:** add the owner's Gemini key and finish the model bake-off.
- **Surprise 1, thinking budget:** Gemini 3.8 Flash returned 21 visible tokens out of 600 and stopped mid-sentence: its hidden reasoning used the answer budget. Fixed with `reasoning_effort: low` in `config/models.yaml` (per-model provider settings). A good fault-library case: "answer cut by the reasoning budget".
- **Surprise 2, grouped citations:** Gemini cites as `[S1, S3]`; the parser now reads groups (test added). Re-scoring from cache moved gpt-oss-120b from 15/16 answered with 1 rejection to 16/16 with none: that rejection was a parser miss, not the model.
- **Surprise 3, free-tier availability:** during the run Google's free tier answered "503 high demand" or hung for Gemini 3.8 Flash, 3.6 Flash and Gemma 4, while Flash-Lite models answered in about 2 s. The bake-off now records failed calls as API errors instead of crashing. Gemini 3.7 Flash failed 12 of 20 calls, 3.8 Flash 14 of 20, both with about 30 s median latency.
- **Result (rules rung, `reports/bakeoff.md`):** gpt-oss-120b key facts 0.91, decision accuracy 1.00, 1.2 s, 0 errors. Qwen 3.8 27B 0.78 / 1.00 / 0.4 s. gpt-oss-20b 0.78 / 0.90. Gemini 3.5 Flash-Lite 0.69 / 0.85 / 2.2 s, 0 errors. Gemini 3.7 and 3.8 Flash: too few completed calls to compare.
- **Quota (read from Groq response headers):** every Groq model has its own 100 requests/day and 8,000 tokens/minute. The planned ~4,000 generations would take 40 days on one Groq model.
- **Box moved:** model (choice narrowed), grader (citation parser fixed).
- **Next:** owner picks the generator given the quota trade-off; then M2.

## 2026-12-18 · M1 · generator chosen

- **Decision (owner):** gpt-oss-120b on Groq answers; the same model on Cloudflare Workers AI is the named backup, used only when Groq returns a daily-quota 429. Judge: Qwen 3.8 27B. Full golden set for launch and release checks only, a 30-question quick set for everything else.
- **Done:** `QuotaExhausted` (429 with a long retry-after or zero remaining requests) instead of minutes of pointless retries; `generate()` tries the backup and every reply records `served_by`, also in the Langfuse generation metadata (`backup_used`). Tests cover both.
- **Open check:** "same model on another host" is an assumption, not a fact: hosts can differ in quantization and defaults. Once the Cloudflare token is in, run the bake-off on the backup and compare before trusting it.
- **Next:** M2 golden set.

## 2026-12-18 · M1 · is the backup host really the same model?

- **Intent:** check the assumption "same model on another host gives the same answers" before trusting Cloudflare as the backup.
- **First run:** Cloudflare gpt-oss-120b scored key facts 0.79 vs Groq's 0.91, with one empty answer. The empty answer had 600 completion tokens and no text: hidden reasoning used the whole budget. Retrying with an explicit `reasoning_effort: medium` (Groq's default) fixed it, so Cloudflare's default reasons longer. Pinned in `config/models.yaml`.
- **Second run:** 0.82 vs 0.91; 16/16 answered, 4/4 refused, decision accuracy 1.00 on both. Only 2 of 16 questions differ, both wording: "the hub subscription" instead of "connectivity" (same meaning, my rule can't see it), and one missing "isolated". On 16 questions that gap is about 2 answers, too small to call; the judge rung at M3 re-checks it.
- **Lesson (fault-library material):** "same model" is not "same system". Host defaults such as reasoning length change behaviour; pin every setting you rely on, and report results split by `served_by`.
- **Box moved:** model (backup host checked), grader (rule misses paraphrases, expected at this rung).
