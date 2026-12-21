# Evaluation runbook

## Start with the result

Open [the scorecard and incident notes](results.md). The original launch measurement is in [m3-launch-decision.json](../reports/runs/m3-launch-decision.json) and the semantic rescore is in [m3-fact-v2.json](../reports/runs/m3-fact-v2.json). Both use the same recorded baseline. Changing the scorer requires a new version and validation. The original run remains useful for comparison.

## Reproduce offline

1. Install with `uv sync --locked`.
2. Run `uv run evals scoring-check` to verify frozen inputs.
3. Run `uv run evals launch-decision`, `uv run evals fault-drill`, and `uv run evals scenario-replay`.
4. Run `uv run evals portfolio-report` and open the result write-up and presentation.
5. For the traffic comparison, run `uv run --extra monitoring evals scenario-replay --evidently`. The generated HTML is local. The JSON is checked in.

## Diagnose an incident

| Symptom | Start with | Next action |
|---|---|---|
| Refusals rise and evidence scores fall | Compare traffic slices to the reference period | Inspect unfamiliar queries. Check traffic mix before changing an evidence threshold. |
| Answers cite old guidance | Check the target snapshot and per-source metadata | Rebuild the index from the approved snapshot. Compare both variants on the same changed questions. |
| Recall falls after a config change | Compare ranks and target-page hits by case ID | Restore the previous config and test changes one at a time. |
| Claim support stays high while fact coverage falls | Compare the references, answer, and per-fact judgments | Check for omissions, paraphrase misses and contradictions. |
| Automated pass rate changes while answers stay fixed | Regrade the same owner-labeled answers | Review false passes as well as agreement. Keep the judged answer and citation evidence fixed. |

## Run live experiments

Use `uv run evals config` to check presence of provider keys. The model clients cache requests locally. Quota failures can pause a run. Replaying the command uses cached completions. `uv run evals scenario-search` uses pinned local models. The first run needs access to download weights. `uv run evals scenario-knowledge` and `uv run evals scenario-judge-swap` use approved hosted models. `uv run evals fact-validate` and `uv run evals fact-rescore` re-run the semantic grading pipeline.

Local Langfuse can import replayed traffic via `uv run evals scenario-replay --trace`. The import creates new observations each time. Treat them as synthetic traffic. Keep service credentials in the ignored local environment.

## Compare a candidate in CI

The GitHub workflow **Paired release check** runs the same command on two committed report paths. It evaluates evidence without model keys.

Run `uv run evals release-check REFERENCE.json CANDIDATE.json`. Both input objects use the same `evaluation` lock ID, `target_snapshot` (A or B), `scorer_version`, and a `metrics` object. Each metric maps a stable case ID to a value between 0 and 1. Required keys are `recall_at_5`, `key_fact_coverage`, `faithfulness`, `citation_validity`, and `out_of_scope_refusal`. Snapshot B also requires `superseded_citations`. Per metric, the baseline and candidate must cover identical IDs. Freeze the aggregation choices before collecting candidate results.

The command fails for mismatched inputs, absolute floor violations, or a sufficiently large paired drop whose bootstrap interval excludes zero. A replay of one metric, such as the W3 recall comparison, cannot approve the whole candidate.

## Tool choices

| Tool | Role here |
|---|---|
| Langfuse | Local trace timeline for retrieval, model calls and simulated traffic. |
| Evidently | Compare distributions over traffic windows. A drift alert points to a change worth investigating. |
| Project scorer and Qwen judge | Inspectable launch checks with frozen inputs, owner calibration and per-fact evidence. |
| Ragas, DeepEval, Phoenix | Candidates for cross-checking or replacing parts of this stack. They are not part of the recorded launch result. |
