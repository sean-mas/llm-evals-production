# Launch bar, release gate and predictions (pre-registered)

Status: **M3 start authorized.** Thresholds and predictions locked before running the baseline. Changes require a dated decision and a new evaluation version.

Golden set v1: 180 questions = 120 normal + 30 changed (answer differs between docs snapshot A and B) + 30 out of scope. Numbers below come from `src/llm_evals/power.py` (tested against a simulation).

## Scoring v1

See the [reference audit](../../reports/golden-audit.json). Run `uv run evals golden-audit` after edits.

- Exact phrase coverage measures wording. Use the [versioned alternatives](../../data/golden/scoring-v1.json) and retain raw scores. A phrase hit cannot establish factual correctness. Refused and rejected answerable questions receive zero coverage.
- For the document change, use the [paired cohort](../../reports/scoring-v1.json). Both arms use the same target snapshot and IDs. Confirmed matches on a new page use the corrected path. Other flagged questions stay in A only. A missing phrase or moved page is a triage signal. Compare only paired, verified items and disclose exclusions and revised sample size.
- For changed questions, require a different engineering decision supported by the two passages. Absence of a preview label alone does not establish general availability. Check for repeated decisions across topics.
- Tune retrieval and prompts on development questions. Keep the approved set for release checks and record every attempt. Repeated tuning on the release set would overstate performance.

## What the set can detect

| Questions | n | 95% interval around a pass rate of 0.85 | Smallest drop a paired comparison catches 80% of the time (churn 2% / 5% / 10%) |
|---|---:|---:|---|
| All answerable (normal + changed) | 150 | ± 0.06 | 0.06 / 0.09 / 0.11 |
| Normal | 120 | ± 0.06 | 0.08 / 0.10 / 0.13 |
| Changed, out of scope, or the quick set | 30 | ± 0.13 | 0.20 / 0.24 / 0.29 |

*Churn* = questions that flip between two runs of the *same* system. Assumed 5% until M3 measures it by running the same version twice.

**Consequences:**
1. Release decisions use the full answerable set (it catches drops of about 0.09).
2. 30-question slices and the quick set only catch big breaks (about 0.24). They are fine for the injected faults and the drills, which break things on purpose, but never enough to call a subtle change safe.
3. The out-of-scope slice is judged against an absolute floor, not by a paired comparison.

## Launch bar (M3 launch check: v1 must pass all, on the full set)

| Box | Metric | Bar | Rung |
|---|---|---:|---|
| Retriever | recall@5: the source page is in the top 5 (answerable questions) | ≥ 0.85 | rules |
| Retriever + generator | out-of-scope questions refused | ≥ 0.80 | rules |
| Generator | faithfulness: share of claims supported by the cited sources | ≥ 0.85 | judge (checked on owner labels) |
| Generator | citation validity: answers whose citations all point to retrieved sources | ≥ 0.95 | rules |
| Answer | key-fact coverage (answerable questions) | ≥ 0.70 | rules |
| Grader | judge agrees with the owner's 20 labels | ≥ 0.80, false passes ≤ 2 | human |

Known before starting: on the 20 dev questions, recall@5 was 11/16, about 0.69. **v1 is expected to fail the retriever bar.** M3 improves it and logs each try, the way a team would before launch.

## Release gate (every change: a week of the scenario, a fault, a candidate)

A change is **blocked** if, against the current production version on the same golden-set version:
- any metric below drops by more than its tolerance, **and** the paired bootstrap interval of the drop excludes zero; or
- any absolute floor is broken.

| Metric | Tolerance (paired) | Absolute floor |
|---|---:|---:|
| recall@5 | 0.05 | 0.80 |
| key-fact coverage | 0.05 | 0.65 |
| faithfulness (judge) | 0.05 | 0.80 |
| citation validity | 0.03 | 0.92 |
| out-of-scope refusal | — | 0.75 |
| superseded citations (changed slice, when B is in the index) | rise of 0.10 | 0.20 |

## Predictions for the six weeks (written before running anything)

| Week | What changes | Prediction | Which loop should catch it |
|---|---|---|---|
| W1 | App teams ask about topics the golden set does not cover (input drift) | Golden scores unchanged (the system did not change); online refusal rate up and top reranker score down by a visible amount | Online (Langfuse + Evidently), **not** the offline gate. Shows why both loops exist |
| W2 | Snapshot B added without removing A (knowledge drift) | Normal slice roughly unchanged. Changed slice: answers cite superseded pages in at least 30% of cases, coverage of the new answers below 0.5 | Offline changed slice + online `cites_superseded` score |
| W3 | Reranker dropped, chunks cut to 200 words (config drift) | recall@5 drops by at least 0.10; **the gate blocks it** | Release gate |
| W4 | Cheaper model, gpt-oss-20b | Key-fact coverage drops by 0.05–0.15 (bake-off: 0.91 → 0.78); more citation rejections; gate likely blocks | Release gate, model box |
| W5 | Judge swapped from Qwen to gpt-oss-20b (same maker as the generator) | Judge pass rate rises with no system change; agreement with the owner's labels falls | Grader box (agreement on owner labels) |

Each prediction is checked in its postmortem (M5): right, wrong, and why.
