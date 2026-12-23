# Evaluation runbook

## Start with the result

Open [the scorecard and incident notes](results.md). The original launch measurement is in [m3-launch-decision.json](../reports/runs/m3-launch-decision.json) and the semantic rescore is in [m3-fact-v2.json](../reports/runs/m3-fact-v2.json). Both use the same recorded baseline. Changing the scorer requires a new version and validation. The original run remains useful for comparison.

## Walk through one answer

1. Search for `n-017` in the [original answer run](../reports/runs/m3-launch.json). The assistant explains that both resource groups are locked during a move and that add, update and delete actions are blocked. The phrase scorer gives zero credit.
2. Find the same ID in the [semantic rescore](../reports/runs/m3-fact-v2.json). Both required facts receive credit. Check the [independent confirmation fixture](../reports/runs/fact-v2-unseen.json) for the scorer’s behavior on separate examples.
3. Open the [guarded prompt comparison](../reports/runs/m7-version-decision-guarded.json). This time the answers changed. The changed-document coverage increase was uncertain and other checks regressed, so the project retained the baseline.

## Reproduce offline

1. Install with `uv sync --locked`.
2. Run `uv run evals scoring-check` to verify frozen inputs.
3. Run `uv run evals launch-decision`, `uv run evals fault-drill`, and `uv run evals scenario-replay`.
4. Run `uv run evals version-compare report --guarded` to regenerate the final paired comparison and adoption decision.
5. Run `uv run evals refusal-fix report` to rebuild both wrong-refusal decisions.
6. Run `uv run evals portfolio-report` and open the result write-up and presentation. It also rewrites the README results block and chart. To refresh the PDF, open `docs/presentation.html` in Chrome and print to PDF without headers and footers.
7. For the traffic comparison, run `uv run --extra monitoring evals scenario-replay --evidently`. The generated HTML is local. The JSON is checked in.

The historical corpus is included in `data/docs/`. The original GitHub source returned 404 during the release review, so rebuilding the snapshots with `evals snapshot` requires a local clone containing the pinned commits and their Markdown blobs. Use the checked-in corpus for the replay and local assistant.

## Diagnose an incident

| Symptom | Start with | Next action |
|---|---|---|
| Refusals rise and evidence scores fall | Compare traffic slices to the reference period | Inspect unfamiliar queries. Check traffic mix before changing an evidence threshold. |
| Answers cite old guidance | Check the target snapshot and per-source metadata | Rebuild the index from the approved snapshot. Compare both variants on the same changed questions. |
| Recall falls after a config change | Compare ranks and target-page hits by case ID | Restore the previous config and test changes one at a time. |
| Claim support stays high while fact coverage falls | Compare the references, answer, and per-fact judgments | Check for omissions, paraphrase misses and contradictions. |
| Automated pass rate changes while answers stay fixed | Regrade the same owner-labeled answers | Review false passes as well as agreement. Keep the judged answer and citation evidence fixed. |

## Run live experiments

Use `uv run evals config` to check presence of provider keys. The model clients cache requests locally. Quota failures can pause a run. Replaying the command uses cached completions. `uv run evals scenario-search` uses local model weights. The first run needs access to download weights. `uv run evals scenario-knowledge` and `uv run evals scenario-judge-swap` use approved hosted models. `uv run evals scenario-facts` rescores the saved document refresh answers by meaning. `uv run evals fact-validate` and `uv run evals fact-rescore` re-run the semantic grading pipeline.

Local Langfuse can import replayed traffic via `uv run evals scenario-replay --trace`. The import creates new observations each time. Treat them as synthetic traffic. Set `LANGFUSE_HOST` and `QDRANT_URL` to local service URLs and keep credentials in the ignored local environment.

## Compare a candidate in CI

The GitHub workflow **Paired release check** runs the same command on two committed report paths. It evaluates evidence without model keys.

Run `uv run evals release-check REFERENCE.json CANDIDATE.json`. Both inputs name the current `evaluation` lock ID, `target_snapshot` (A or B), and the same `scorer_version`. Each entry in `metrics` maps a locked case ID to a value between 0 and 1. `recall_at_5`, `key_fact_coverage`, `faithfulness` and `citation_validity` require every answerable case for the target snapshot. An answerable refusal receives zero for the answer metrics. `out_of_scope_refusal` requires every out-of-scope case. B also requires `superseded_citations` for each changed case. These per-case comparisons use an average over questions. The historical launch claim-support rate counts individual claims.

The command fails for mismatched inputs, absolute floor violations, or a sufficiently large paired drop whose bootstrap interval excludes zero. A replay of one metric, such as the W3 recall comparison, cannot approve the whole candidate.

The [original power table](adlc/gate.md#what-the-set-can-detect) was a planning estimate for a one-sided paired test. The implemented bootstrap gate also checks tolerances and floors, so the planning estimates do not describe its measured detection rate.

## Tool choices

| Tool | Role here |
|---|---|
| Langfuse | Local trace timeline for retrieval, model calls and simulated traffic. |
| Evidently | Compare distributions over traffic windows. A drift alert points to a change worth investigating. |
| Project scorer and Qwen judge | Inspectable launch checks with frozen inputs, owner calibration and per-fact evidence. |
| Ragas, DeepEval, Phoenix | Candidates for cross-checking or replacing parts of this stack. They are not part of the recorded launch result. |
