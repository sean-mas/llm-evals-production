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

## 2026-12-19 · M3 · retrieval before generation

[Recorded baseline](../../reports/runs/m3-search.json) on A with the unmodified configuration and in-memory Qdrant. The expected page appeared for 141 of 150 answerable questions (0.94). The expected page was present for 115 of 120 normal questions and 26 of 30 changed questions. Page recall clears the 0.85 bar. The correct page can contain an irrelevant chunk, so this does not establish answer quality.

The evidence filter would stop 9 answerable questions, 7 with the expected page retrieved. It would also stop 23 of 30 out-of-scope questions. The model can still decline the rest. Keep the threshold unchanged for this baseline. Diagnose weak evidence on separate calibration data before a new release attempt.

The [blind sample](../../reports/review/answer-check.html) uses a fixed seed and only answerable questions, with changed cases deliberately overrepresented. Treat refusals as failed answers here. Do not extrapolate its pass rate to all traffic. The independent judge sees the response, reference and citations without the owner's labels. The owner sample checks the binary verdict, not every claim.

Baseline provenance after the M2 squash merge: search commit `c42c837` corresponds to `78d4777`, and generation commit `ce8bd3f` to `93d550d`. Verified identical trees before recording this mapping. The original run files retain their actual execution SHAs. The [answer sample](../../reports/runs/m3-label-sample.json) contains 18 Groq generations and 2 evidence-gate stops.

## 2026-12-19 · M3 · grader checked against owner labels

The [owner labels](../../data/golden/m3-owner-labels.json) include 17 passes and 3 fails. The [grader run](../../reports/runs/m3-judge.json) agreed on 90%, with 0 false passes and 2 false fails (c-007, c-029). It passed the pre-registered binary agreement gate. One disagreement was a refusal the owner accepted. Preserve the verdict as submitted. There were only three human failures, so false-pass performance remains uncertain. This check validates the binary decision on this sample. Individual claim support still needs its own review for stronger evidence.

Groq rejected an uncached request above its free output-token cap. Keep cache hits from the original budget and cap fresh requests at 950. The run records the budget per row and used the same judge and rubric throughout.

The full launch run reuses the recorded ranked passages and 20 sampled answers. All 30 out-of-scope questions were refused. The in-progress file records each response; full-set answer coverage, citation validity and claim support are pending. Claim support is measured on delivered answers to answerable questions. Refusals and citation rejections are measured separately, and missing claim extractions leave that metric unresolved.

## 2026-12-19 · M3 · launch blocked on key-fact coverage

The [decision checkpoint](../../reports/runs/m3-launch-decision.json) covers 117 of 180 questions. Phrase coverage averaged 50.7% across 87 completed answerable questions. Even awarding perfect coverage on every remaining question that could pass the pre-recorded evidence gate gives a maximum of 68.7%, below the pre-registered 70% floor. The launch verdict is blocked regardless of the remaining checks. The baseline and claim audit continue to measure the remaining diagnostics.

A phrase miss is evidence about the frozen scorer. For example, n-022 received no phrase credit for proposing separate connectivity management groups for conflicting regulations, while the validated grader accepted its meaning and citation. Missing or stale facts and answerable refusals remain separate failure modes. Keep the original launch evidence and develop the next scoring rule against independently reviewed examples.

## 2026-12-19 · M3 · full baseline confirms launch block

The [full baseline](../../reports/runs/m3-launch.json) recorded 180 responses. Key-fact coverage was 47.2% on 150 answerable questions, against a 70% requirement. Raw coverage before the editorial scoring overlay was 44.8%. There were 12 refusals on answerable questions. Of the 138 attempted answers, all had in-range citations. All 30 out-of-scope questions were refused. Groq served 113 requests and the configured Cloudflare backup served 35. The local gate stopped 32 questions before generation.

The [claim-support run](../../reports/runs/m3-launch-judge.json) paused after 96 of 138 answers when Groq returned its daily quota limit. It had found support for 365 of 370 extracted claims. That partial count is a diagnostic. The launch claim-support gate remains pending. One malformed result was retried with a compact JSON instruction under the same rubric. The retry is recorded per row. The no-go holds regardless of the remaining claim judgments.

## 2026-12-21 · M3 · claim audit complete

The [launch scorecard](../../reports/runs/m3-launch-decision.json) records support for 502 of 509 extracted claims across all 138 delivered answers (98.6%, above the 85% bar). Claim support checks statements the assistant made. It cannot credit required facts the assistant omitted, and the owner calibrated answer verdicts rather than individual claim labels. The launch remains blocked on 47.2% key-fact coverage against the 70% bar.

The phrase rules awarded zero to eight delivered answers the owner passed. Across the full run, the rules awarded zero to 42 answers the automated grader passed. That disagreement includes phrasing differences and needs independent review before using it as a quality measure. For example, n-017 says the two resource groups are locked for the duration of the move and prevents add, update, or delete actions. It received zero phrase credit despite expressing both expected facts. The audit also found genuine discrepancies. On c-029 the answer omitted the ARM templates named in the snapshot A reference.

Granting perfect coverage to the 25 cases that either refused or delivered an answer without retrieving the exact reference passage would raise coverage only to 63.5% if all other answers stayed the same. First, validate a scorer that checks for each required fact by meaning. Use held-out examples with paraphrases, omissions and contradictions and keep explicit checks on version-sensitive facts. Freeze the new scoring rules before running them across the baseline. Use the remaining misses to decide what the assistant needs to change.

## 2026-12-21 · M3 · semantic scorer protocol

The owner authorized version 2 and rescoring the same baseline. Before looking at its outputs, fix the validation bar at 90% three-way fact agreement, at most one false credit, and zero contradictions credited. The separately authored development fixture covers paraphrases, omissions, wrong versions, numbers, scope and polarity. Its labels are withheld from the scorer. It serves as a targeted check, with limited evidence for real-world generalization. The original 70% launch bar and v1 result remain in the record. Other launch checks refer to the same original 180 responses.

## 2026-12-21 · M3 · validated semantic rescore in progress

Four candidate experiments did not clear the pre-registered validation gate. The fact-ID scorer with a separate exclusivity check did. All failed runs are retained. The approved version matched 53 of 54 fact labels with zero false credits and zero contradictions credited. The GitHub artifact retains the original sealed launch answers and phrase result. Provider quota stopped the full semantic run after 92 of 138 delivered answers. With answerable refusals counted, the final score is bounded between 57.7% and 88.3% until the remaining judgments arrive.

## 2026-12-21 · M4–M6 · replay and evidence

The [fault matrix](../../reports/runs/m4-fault-drill.json) contains 13 scripted single-fault cases and seven controls. All 20 were classified as designed with zero false alarms. The rules and mutations share a lab environment. This is an integration check and provides limited evidence about live incidents.

W1 reweights recorded events and uses [Evidently](../../reports/runs/m5-evidently.json) to inspect changes in refusal, evidence score and traffic mix. W2 and W3 run real retrieval with pinned local encoders. W4 uses a paired development bake-off. W5 compares both models on the same owner-labeled answers and includes an all-pass control to show why agreement alone can miss false passes. [The generated results](../results.md) distinguish measured behavior, replay and pending evidence. A [local runbook](../runbook.md) documents how to rebuild the portfolio from the private GitHub branch.

W2 completed the paired generation run on all 30 changed-document questions in each arm. The mixed index cited superseded guidance in 20 of 30 answers. Rebuilding on B removed stale citations, raised page recall from 80% to 90%, and moved B phrase coverage from 35.0% to 43.9%. That last metric still showed missed wording and facts. The fix removes stale evidence and leaves broader answer coverage to the release check. See [paired answers](../../reports/runs/m5-knowledge-answers.json). The keyless replay also passed in a clean checkout, and local Langfuse returned all six incident summary observations.

## 2026-12-21 · M3 semantic rescore complete

Groq accepted the retry. The validated semantic scorer covered all 138 delivered answers. The 12 answerable refusals stayed at zero and the 30 out-of-scope responses retained their refusal scores. The [full rescore](../../reports/runs/m3-fact-v2.json) reached 83.7% against the existing 70% bar. The v2 simulated launch gate passes. The historical phrase result remains 47.2%. These versions measure the same saved generation, so the difference reflects scoring.

The [untouched confirmation fixture](../../reports/runs/fact-v2-unseen.json) matched 17 of 18 labels with zero false credits. The fixture is small and independently authored from the saved launch answers. Changed-document coverage was 66.7%, compared with 87.9% on ordinary cases. Prioritize version-sensitive answer completeness in a follow-up. M4–M6 measurements, portfolio notes and keyless replay are available from the README. The repository is private.

## 2026-12-21 · Follow-up · version-aware answers

The completed baseline cleared the semantic release check and landed on the private default branch. The owner requested a paired follow-up on the same 180 questions. Changed questions showed both missing evidence and generation issues, including guidance applied outside its intended scope and omitted limits. The candidate changes the prompt only, preserves the document snapshot, ranking, gate and citations, and uses the original generator host wherever the baseline generated. Prepare it on separately authored scope, limit, partial-answer, exception, status and refusal examples. Groq's fact-judge quota was unavailable for the development grading, so Codex inspected the actual fixture answers and recorded a tie. This is a small smoke check. The frozen semantic judge and claim rubric remain the launch comparison tools.

The original prompt candidate generated for all 30 changed cases. It recovered an omitted subscription limit, but two replies were rejected by the citation gate, and an out-of-scope request received an answer. The secondary phrase diagnostic on the changed slice rose from 38.3% to 41.7%. The frozen semantic gate is the primary comparison and remains pending. The guarded variant retains existing refusals and reuses the v1 answer when the new answer fails citation validation or abstains. This policy was introduced after observing the raw candidate regressions and is recorded separately. In live use it would require a v1 call before any eligible v2 rewrite. Guarded replay reuses stored v1 answers when selected.

## 2026-12-22 · Follow-up · baseline retained

The guarded comparison completed all 180 responses and 150 fact grades. Changed-document semantic coverage moved from 66.7% to 68.3%, and its paired confidence interval included zero. Standard coverage fell from 87.9% to 86.4%. Claim support on the same 28 delivered changed-document answers fell from 98/102 to 98/106. Refusal, answer rate, citation validity and frozen retrieval were preserved.

The release decision is final because measured regressions violate the no-harm requirement. The overall claim-support audit reached 47 of 138 delivered answers and is separate from the release decision. Retrying Groq hit its quota limit. The default prompt configuration remains v1. The [paired scorecard](../../reports/runs/m7-version-decision-guarded.json) records the full response run, complete fact comparison, complete changed-document claim comparison, and explicitly partial overall claim audit.

## 2026-12-23 · Follow-up · overall claim audit complete

Groq completed the audit on all 138 delivered guarded answers. Overall claim support was 476/490 (97.1%) against the baseline's 502/509 (98.6%). The judge extracted different numbers of claims from the two versions. One inconsistent judge response was retried with a reminder that a passing answer must contain supported claims, and the affected row carries a retry marker. The baseline remains selected. The [case study](../results.md) now includes the full audit.

## 2026-12-23 · Portfolio release review

A fresh checkout reproduced the recorded evaluation, fault drill and final prompt decision without provider keys. CI now also rebuilds the guarded comparison before generating the presentation and scorecard. The runbook follows a recorded paraphrase through both scorers so a reader can check what changed.

Microsoft Learn remains accessible. The original GitHub snapshot source returned 404 during review. Both pinned source trees point to the same license file, which matches the Creative Commons Attribution 4.0 text retained in public source mirrors. A failed upstream read now leaves the checked-in corpus intact. A regression test covers a partial read failure.

The independent review reproduced the saved results and identified incomplete-input paths in the release checks. The paired gate now requires every locked ID for each metric. The portfolio rebuild derives coverage from the saved fact rows and checks their baseline and scorer provenance. A second source audit found three invalid changed-document references. The [sensitivity check](../results.md#reference-quality-audit) preserves the original set and recomputes both arms with the same exclusions. The baseline decision holds.

The follow-up review checked failure paths and evidence identity. The release check now derives judge agreement from the owner labels and stored judgments. Candidate grades carry fingerprints of the effective answer and cited passages. Fingerprints were added to the original committed grades using the recorded responses and unchanged corpus. No grades or answers were replaced. Snapshot refreshes also refuse to replace a directory containing unmanaged files or links.

## 2026-12-23 · W2 rescored by meaning, portfolio story reworked

The document refresh result still used the exact-phrase scorer that the launch check had shown to undercount. The frozen, validated meaning-based scorer graded the same saved answers. Coverage was 66.7% with mixed pages and 75.0% after removing old pages, against a 65% release floor. Exact phrases had given 35.0% and 43.9%. The assistant did not change. The gain between the two indexes is uncertain because its interval includes zero. See the [per-fact grades](../../reports/runs/m5-knowledge-facts.json).

Ten of the 30 answers still miss a fact. Two lack the expected page in the search results, one is a refusal despite the page being found, and seven answered without a required detail. These are release questions, so any fix must be developed on separate examples.

The results now compare every prediction with its measurement and show grader agreement next to a grader that always says pass. They also state that the follow-up prompt was rejected by a stricter rule than the pre-registered one. The internal planning page `plan.html` was removed. W4 still uses exact phrases.

## 2026-12-23 · Published with a cleaned history

The owner approved publishing. An internal planning page was removed from every earlier commit, so commit IDs changed. Nothing else in the earlier commits was altered. Run files keep the commit IDs recorded when they ran, which refer to the history before this cleanup.

## 2026-12-23 · Wrong refusals: two fixes tested, both rejected

The launch run refused 12 of 150 answerable questions. New casually worded questions showed a much higher rate: 20 of 60 on the fresh set. The launch questions were too tidy to show it.

The rule and questions were committed before any run. Attempt 1 loosened the evidence threshold to -8, chosen on 70 practice questions. On 90 unseen questions it raised answered real questions from 34 to 56 of 60 and off-topic answers from 1 to 5 of 30. Attempt 2 kept the threshold and gave weak evidence a second look with a stricter prompt. On 98 fresh questions, answered real questions rose from 40 to 59 of 60 and off-topic answers from 0 to 6 of 38. The limit was one more. Both were rejected and production is unchanged.

Surprise: on the launch set the second look answered 8 of 9 stopped questions with no extra off-topic answer. That set alone would have hidden the side effect. The grader quota ran out, so the second look has no fact or claim scores. See the [rule](refusal-fix.md) and the [decision record](../../reports/runs/m8-refusal-decision.json).

## 2026-12-24 · Purpose stated up front

The slides and README now open with what the project is for: showing the evaluation process, with the assistant as the example. The owner decided to stop the wrong-refusal work after two rejected fixes.
