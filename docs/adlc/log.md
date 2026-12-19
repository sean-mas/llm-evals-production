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

## 2026-12-18 · M2 · drafting the golden set (in progress)

- **Owner decisions:** Gemini 3.7 Flash drafts (third maker: neither generator nor judge), Flash-Lite as named backup; 180 questions = 120 normal + 30 changed + 30 out of scope.
- **Done:** passage picker spread over 119 of 122 pages; old/new pairing from the snapshot diff (113 pairs); automatic checks (key facts verbatim in the passage, at most 6 words, question does not copy the passage, near-duplicate removal, version hints); power check (`power.py`, tested against simulation); draft of the pre-registered gate (`docs/adlc/gate.md`); review page for the owner's checks, saving verdicts to the artifact database.
- **Surprise 1, power is better than I said:** I told the owner 180 questions detect a drop of about 0.18. The paired comparison on 150 answerable questions detects about 0.09 (at 5% churn). But each 30-question slice detects only about 0.24, so slices never prove a change is safe.
- **Surprise 2, the drafter was mostly down:** Gemini 3.7 Flash returned 503 or hung; after its free daily quota ran out it returned 429. Of the normal-slice batches most came from Flash-Lite. Every item records `drafted_by`; the owner's check shows whether it mattered. A cached re-run (`llm.lookup`) means no call is ever paid twice.
- **Surprise 3, "changed" questions are hard to draft:** v1 kept 20 of 37, and a spot check found rewording-only pairs and questions saying "in the updated guidance". v2 prompt + stricter checks (each version's key facts absent from the other passage, no version words) kept 16, of which about half look good. Then Flash-Lite's daily quota ran out too.
- **Selected so far:** 120 normal, 30 out of scope, 16 changed.
- **Next:** owner checks 16 normal + 7 out-of-scope candidates; decide how to fill the changed slice.

## 2026-12-18 · M2 · owner's check, round 1

- **Result:** 23 of 23 correct (16 normal, 7 out of scope), 0 fixes, 0 rejects. Pre-registered rule (reject at most 10%) passes. With 0 errors in 23, the 95% upper bound on the error rate of these slices is about 12% (rule of three), so "no errors found" does not mean "no errors".
- **Owner's note on o-013** ("How do I configure an AKS cluster autoscaler using the Azure CLI?"): a benign question someone would really ask; refusing is right, but it should not feel like a wall. Product idea for later: a refusal that points somewhere useful (e.g. the AKS docs) instead of only "NOT IN THE DOCS". Refusal *quality* is a different metric from refusal *correctness*; noted for M3.
- **Drafter quality:** most checked normal items came from the backup Flash-Lite; none was wrong. The backup was good enough for this slice.
- **Owner decision (Q1a):** the changed slice is re-drafted tomorrow by Gemini 3.7 Flash once its quota resets (`GOLDEN_PRIMARY_ONLY=1`), and the owner checks every changed question, not a sample of 7.

## 2026-12-19 · M2 · recovery and scoring audit

Recovered the four page-diff batches from the interrupted Claude session. Used cached local embeddings for duplicate detection. No generation or judge calls. The locked normal and refusal rows match the committed round-one candidates. The owner approved Claude drafting after the earlier Gemini decision. Codex edited facts and references, including mapping two migration questions to the actual policy migration passages. These edits require review like every other changed draft.

[Audit](../../reports/golden-audit.json) shows 32 changed drafts, 2 removed and 30 selected. Both versions of the changed references receive full phrase credit. That checks consistency only. In the normal slice, 48 of 120 references miss a phrase and mean coverage is 0.7347. Separately 39 normal rows lack a matching page with all phrases in B. These flags may overlap. A moved page or a synonym can cause either issue.

Next, use the [standalone review](../../reports/review/changed-check.html) and download verdicts. Check for overlapping traffic logging questions and cases where only the preview wording differs. Resolve the audit before approving the [gate](gate.md). No freeze or M3 run yet.

## 2026-12-19 · M2 · owner review complete

The pasted verdicts matched every changed card in order, with no duplicates. All 30 were marked correct. Together with round one, 53 sampled items were accepted, with no fixes or rejections. See [verdicts](../../data/golden/human-check.json) and [selection audit](../../reports/golden-audit.json). Both rounds are locked. Scoring validation and launch criteria remain open.

## 2026-12-19 · M2 scoring v1

Owner requested both fixes and the M3 start. Kept the planned thresholds and predictions unchanged. [Scoring report](../../reports/scoring-v1.json) records full self-credit on 150 A and 116 B references. The original missing-phrase list remains for comparison. Alternatives are editorial and specific to each question. Four requirements that repeated the premise or requested irrelevant details were removed with reasons. Self-credit tests consistency and cannot validate unseen answers.

Of the 39 flagged B cases, 5 have verified evidence. The remaining 34 are excluded only for B and paired runs. These exclusions limit generalization to topics that disappeared. The unchanged normal subset relies on same-page phrase presence, which cannot detect a reversal of meaning. The full-set power estimate does not apply to smaller paired comparisons.
