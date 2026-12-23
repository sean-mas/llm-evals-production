# Decisions

Each choice with an alternative: what, why, what was not picked.

| Date | Decision | Why | Not picked |
|---|---|---|---|
| 2026-12-17 | System under test is a new RAG system | The 135M fine-tuning hybrid scored 0.28 on its stress set; no team would ship it | Reusing the fine-tuning system |
| 2026-12-17 | Azure landing zone docs (CAF "Ready") | Mirrors the owner's earlier work; real drift between versions; CC BY 4.0 | Kubernetes docs; GitLab handbook; synthetic policies |
| 2026-12-17 | Commit the extracted corpus (2.4 MB of Markdown) | Reproducible without cloning a 1 GB repo; pinned by commit and hash | Fetch at run time |
| 2026-12-17 | Langfuse self-hosted in Docker Compose, UI on port 3200 | One command for anyone; 3000 (Grafana) and 3100 (capstone Langfuse) are taken locally | Langfuse Cloud |
| 2026-12-17 | Internal services have no host ports | Avoid clashes with course containers (5432, 6379, 9000); smaller attack surface | Official compose ports |
| 2026-12-17 | Generator by bake-off of free hosted models | "It has to be good" becomes a measured choice | Local 3–8B model; picking Gemini without measuring |
| 2026-12-17 | Pin Langfuse server to 4.100.0 (not the floating `4` tag) | The local `4` tag was an older 4.45 image (pulled by another project) that rejects scores from Python SDK 5.3; pinning also keeps the other project's image untouched | Floating tag; downgrading the SDK |
| 2026-12-17 | Citation check accepts `[S2]` and `【S2】` | gpt-oss writes CJK brackets; rejecting them would score a formatting habit as a grounding failure | Forcing one format in the prompt only |
| 2026-12-17 | Hybrid search: BM25 + bge-small-en-v1.5 vectors, reciprocal rank fusion, ms-marco MiniLM cross-encoder reranker | Standard, small, runs on a laptop; exact names (policy and module names) need the keyword leg | Vector only; a larger reranker (slower on CPU) |
| 2026-12-17 | Bake-off scored on rules only | The judge is not checked against human labels until M3; an unchecked judge would pick the model | Judge-scored bake-off |
| 2026-12-18 | Per-model request settings in `config/models.yaml`; Gemini 3.8 Flash gets `reasoning_effort: low` | With defaults its hidden reasoning used the whole answer budget (21 visible tokens of 600, answer cut mid-sentence). Each model otherwise keeps its provider default | Raising `max_tokens` for everyone (changes every model's cache key and burns quota) |
| 2026-12-18 | Citation parser reads groups like `[S1, S3]` | Gemini groups citations; the old pattern missed them | One citation style forced by the prompt |
| 2026-12-18 | Generator: `groq:openai/gpt-oss-120b` (owner's pick) | Best bake-off row: key facts 0.91, decision accuracy 1.00, 0 API errors | Qwen 3.8 27B (0.78, same quota), Gemini 3.5 Flash-Lite (0.69), Gemini Flash (most free-tier calls failed) |
| 2026-12-18 | Backup host: the same model on Cloudflare Workers AI, used only when Groq's daily quota is out; every reply records `served_by` | Groq allows 100 requests/day per model; Cloudflare's 10k neurons/day buys about 190 more answers. Same model, so scores stay comparable, and the switch is visible in traces | Silent fallback to another model (hides a model change); waiting 40 days |
| 2026-12-18 | Judge: `groq:qwen/qwen3.8-27b` in `config/evals.yaml` | Different maker from the generator (self-preference bias); own 100/day counter | gpt-oss-20b (same family as the generator) |
| 2026-12-18 | Run sizes: full golden set only for launch and release checks; fixed 30-question quick set for faults, drills and weekly checks | Keeps the whole plan to about 4–5 days of free quota | Full set for every run |
| 2026-12-18 | Cloudflare backup pinned to `reasoning_effort: medium`; accepted as backup, results always split by `served_by` | Its longer default reasoning emptied one answer; pinned, it matches Groq on decisions (1.00) and differs only in wording on 2 of 16 questions | Dropping the backup (back to 100 answers/day) |
| 2026-12-19 | Owner chose Claude for changed drafts. Preserve drafting credit and mark Codex edits. | Gemini quota blocked the run. All changed items require owner review. | Silently changing drafter or accepting machine labels |
| 2026-12-19 | Lock reviewed slices and audit references before evaluation | Question IDs can move on rebuild. Exact matching can penalize the reference itself. | Resampling reviewed rows or tuning on the release test |
| 2026-12-19 | Preserve raw questions and use an independently versioned phrase overlay, frozen before the M3 baseline | Accept equivalent wording without looking at generated answers. Keep raw metrics visible. | Rewriting owner labels or tuning after model runs |
| 2026-12-19 | Exclude unverified B references from both sides of paired runs and preserve A launch coverage | A missing source is not evidence the assistant failed. | Guessing a new answer, or mixing denominators |
| 2026-12-19 | Evaluate the current threshold before calibrating a candidate | Preserve a genuine first baseline. Investigate page misses separately from weak evidence. | Adjusting the filter on the release evaluation set |
| 2026-12-19 | Preselect normal and changed questions for grading and hide automatic scores | Avoid selecting only fluent answers or influencing owner labels. Refusal behavior on out-of-scope questions has a separate rules check. | Picking examples after reading outputs |
| 2026-12-21 | Version semantic key-fact scoring with a separate exclusivity check and preserve the original gate record | Verify paraphrases and scope independently from claim support. Keep both results on identical responses. | Changing the launch bar or replacing the original evidence |
| 2026-12-23 | Rescore the saved W2 answers with the frozen meaning-based scorer and show both scores | The launch check had already shown that exact phrases undercount correct answers | Changing the prompt or search until the old score passed; tuning on the 30 release questions |
| 2026-12-23 | Always show grader agreement next to a grader that says pass to everything | Most sampled answers are good, so agreement alone looks better than it is | Reporting agreement alone |
| 2026-12-21 | Use both actual retrieval variants and labeled replay for the incident story | Measure changes where a real comparison is available and show synthetic controls clearly. | Presenting replay signals as observations from live customers |
| 2026-12-23 | Reject both fixes for wrong refusals and keep the threshold at 0 | Each answered more off-topic questions than the limit written beforehand | Relaxing the limit after seeing the results; reporting only the gain in answered questions |
| 2026-12-23 | Stop grading the second look once the off-topic check had failed | The remaining scores could not change the decision and the free grader quota was used up | Waiting hours for quota; switching to a grader that has not been validated |
