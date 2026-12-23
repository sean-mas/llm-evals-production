# Project status

The completed baseline, six incident exercises and presentation are complete. The version-aware prompt was tested on that same set and the baseline was retained.

| Area | Status | Evidence |
|---|---|---|
| M0–M1 · Assistant and infrastructure | Complete | Two pinned public Azure documentation snapshots, hybrid retrieval, cited answers, local Langfuse and CI |
| M2 · Evaluation data and release targets | Complete | The 180-case set includes 150 answerable questions and 30 out-of-scope questions. Owner reviews are locked. |
| M3 · Baseline evaluation | Pass | Semantic coverage 83.7% against the 70% target. Normal 87.9%, changed-document 66.7%. The original phrase result and scorer validation remain in the [scorecard](results.md). |
| M4 · Fault isolation | Complete | 13 scripted single faults and 7 controls in the [replay drill](../reports/runs/m4-fault-drill.json). |
| M5 · Drift and release checks | Complete | A launch check plus five simulated changes, local traces, Evidently traffic comparison, and the paired release workflow. The [incident results](results.md) distinguish replay and actual experiments. |
| M6 · Portfolio packaging | Ready | [Presentation](presentation.pdf), [speaker notes](presentation-notes.md), [runbook](runbook.md), and a clean, keyless checkout verification. |
| Follow-up · Changed-document answers | Baseline retained | All 180 responses and 150 fact grades completed. Standard coverage and changed-document claim support fell. The overall claim audit is complete across all 138 delivered answers. |
| M8 · Wrong refusals | Two fixes rejected | Both answered more real questions and too many off-topic ones on unseen questions. See the [rule](adlc/refusal-fix.md) and [results](results.md#fixing-wrong-refusals). |

## What remains

- Fix wrong refusals on short, casual questions with a new approach, new questions and a new rule.
- Resolve the remaining version-sensitive errors. A source-selection or reference issue can remain even when the answer prompt improves.
- A public portfolio listing or live deployment would be a separate decision. Current traces and traffic are local or simulated.

## Candidate checkpoints

The raw prompt candidate completed the 30 changed questions. Phrase coverage moved from 38.3% to 41.7% on that slice, a secondary diagnostic. It also introduced citation rejections and an out-of-scope answer. The guarded candidate preserves baseline decisions and validates replacement answers. Fact coverage and claim auditing are complete. See the paired results and no-go in the [scorecard](results.md). The guarded replay uses recorded answers from both prompts; running both live adds model work.

To reproduce or resume the follow-up use `uv run evals version-compare generate --guarded`, `uv run evals version-compare semantic --guarded`, `uv run evals version-compare claims --guarded`, and `uv run evals version-compare report --guarded`. Keep the raw artifacts for the paired audit.
