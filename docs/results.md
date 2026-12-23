# Launch decision and incident notes

**PASS on the semantic run.** Coverage comparison 47.2% → 83.7% on the same 180 saved responses. The coverage bar is 70%.

Semantic coverage was 87.9% on normal questions and 66.7% on changed-document questions. The latter is the priority for follow-up.

| Launch check | Measured | Bar |
|---|---:|---:|
| Reference page in top 5 | 94.0% | 85% |
| Out-of-scope refused | 30/30 | 80% |
| Valid citation IDs | 100.0% | 95% |
| Claim support in delivered answers | 502/509 | 85% |
| Key-fact coverage v2 | 83.7% | 70% |
| Owner-grader agreement | 90% | 80% |

The semantic grader matched 53/54 development fact labels and credited 0 false facts. The questions were separate from the release set. Earlier versions were revised against these kinds of examples, so this is a targeted validation. Claim support and required-fact coverage measure different properties. The untouched confirmation set matched 17/18 with 0 false credits.

| Week | Signal and decision |
|---|---|
| W0 · Launch | The original phrase gate failed. Semantic result **PASS**. |
| W1 · Traffic shift | Replaying a larger share of out-of-scope requests raised refusals from 21.7% to 59.2%. Review incoming topics before changing the answer threshold. |
| W2 · Stale documents | Superseded passages appeared in 97% of changed-question retrievals. Stale citations 67% → 0% after removing stale pages. Fact coverage by meaning 66.7% → 75.0%, above the 65% floor. The gain is uncertain because its interval includes zero. Exact wording scored the same answers 35.0% → 43.9%. |
| W3 · Search config | Recall 94% → 90%. The recall gate did not block this variant. Review ranking and run answer checks before promoting it. |
| W4 · Generator swap | Dev phrase coverage 91.2% → 78.1% on 16 paired cases, scored by exact wording only. The interval includes zero. |
| W5 · Grader swap | Real swap agreement 90% → 90%. The alternative judge recorded 0 false passes and changed 2 individual verdicts. |

The fault replay classified 20/20 scripted cases with 0 false alarms. It checks single-fault wiring against recorded traffic. It does not estimate production detection performance.

## Predictions against results

I wrote these [predictions](adlc/gate.md) before the runs. The wrong ones taught me the most: this search setup was sturdier than I expected, and swapping the grader changed individual verdicts while the averages stayed flat.

| Change | Predicted before the run | Measured | Prediction |
|---|---|---|---|
| Launch | Search misses its 85% bar | Search found the right page for 94% | **Wrong** |
| W1 · New user questions | Refusals rise, search scores fall | Refusals 22% → 59%, mean score 3.3 → 0.1 | **Right** |
| W2 · Outdated docs left in | At least 30% of answers cite old pages, coverage below 50% | 67% cite old pages, coverage 67% by meaning | **Partly** |
| W3 · Cheaper search | Recall drops 10+ points, gate blocks it | Recall 94% → 90%, gate did not block it | **Wrong** |
| W4 · Cheaper model | Coverage drops 5 to 15 points, gate likely blocks it | Coverage 91% → 78% by exact wording on 16 questions, gate did not block it | **Partly** |
| W5 · Different AI grader | Pass rate rises, agreement with me falls | Pass rate 75% → 75%, agreement 90% → 90% | **Wrong** |

The W4 prediction was informed by the earlier model bake-off, and W4 replays that same bake-off.

## Can the AI grader be trusted?

I labelled 20 answers without seeing the automatic scores, then compared. Agreement alone is misleading when most answers are good, so I check it against a grader that always says pass.

| Check on the same answers I labelled | AI grader | A grader that always says pass |
|---|---:|---:|
| Agrees with me | 90% | 85% |
| Bad answers it let through | 0 of 3 | 3 of 3 |
| Agreement beyond chance (Cohen's kappa) | 0.69 | 0.00 |

The bad answers it let through are the number to watch. With only 3 bad answers in the sample, this is a minimum check. More labelled failures would make it stronger. My [AI judges study](https://github.com/sean-mas/llm-judge-reliability) shows how misleading raw agreement can be on harder material.

## Fixing wrong refusals

The assistant refused 12 of 150 answerable launch questions. On fresh, casually worded questions it refused 20 of 60. The launch questions were tidier than real ones and hid most of the problem.

I wrote the [rule](adlc/refusal-fix.md) first, tuned on practice questions and tested each fix once on questions it had not been tuned on. A fix could answer at most one more off-topic question than before.

| Fix | Real questions answered | Off-topic wrongly answered | Decision |
|---|---:|---:|---|
| Looser threshold | 34 → 56 of 60 | 1 → 5 of 30 | Reject |
| Second look | 40 → 59 of 60 | 0 → 6 of 38 | Reject |

**Looser threshold** lets weaker search results through to the model. Fact coverage rose from 48% to 83%. **Second look** keeps the threshold and sends weak results to the model with a stricter prompt. The two test sets differ, so compare each fix with its own starting point.

The second look still answered a question about this company’s own contract with general guidance. That is the kind of confident wrong answer the check exists to stop.

On the launch set, the second look answered 8 of 9 stopped questions and 0 of 23 stopped off-topic ones. With the launch set alone, I would have missed the side effect.

Not measured: fact coverage and claim support for the second look, and part of the claim support for the looser threshold. The free daily grader quota ran out. Both fixes had already failed a required check, so those scores could not change either decision. The questions were written by Claude and not reviewed by me.

[Decision record](../reports/runs/m8-refusal-decision.json)

## Follow-up · New prompt for changed documents, rejected

The guarded prompt was evaluated on the same 180 questions with fixed retrieval. It kept baseline refusals and reused baseline answers when a proposed replacement failed validation.

| Check | Baseline | Guarded |
|---|---:|---:|
| Changed documents fact coverage | 66.7% | 68.3% |
| Standard questions fact coverage | 87.9% | 86.4% |
| Overall fact coverage | 83.7% | 82.8% |
| Claim support on 28 changed-document answers | 96.1% (98/102) | 92.5% (98/106) |
| Out-of-scope refusal | 100% | 100% |
| Valid citation IDs | 100% | 100% |
| Overall claim support | 98.6% | 97.1% |

The changed-document coverage increase was small and its confidence interval included zero. Standard coverage and changed-document claim support fell, so the baseline remains the selected version. The completed audit covered all 138 delivered answers.

The [launch rules](adlc/gate.md) alone would not have blocked this prompt, because each drop was within their 5-point tolerance. I used a stricter rule for this optional change: improve the changed-document answers and lower nothing else. That rule was written for this follow-up and was not pre-registered. A second prompt also adds cost and upkeep, and an uncertain gain did not justify it.

[Paired scorecard](../reports/runs/m7-version-decision-guarded.json)

## Reference quality audit

A source recheck found these issues in the frozen changed-document set. The original scores remain.

- `c-003` · The question asks where to assign workload roles. Snapshot A already recommends subscription or resource-group scope. The frozen fact checks billing wording instead. [Snapshot A](../data/docs/A/ready/landing-zone/design-area/identity-access-landing-zones.md)
- `c-011` · The reference says no placement subscription is given. The same snapshot specifies the connectivity subscription and says all landing zone and platform VNets should use the plan. [Snapshot A](../data/docs/A/ready/azure-best-practices/virtual-wan-network-topology.md)
- `c-028` · The reference rules out multiple tenants. Snapshot A recommends a single tenant and permits additional tenants when the corporate tenant cannot meet requirements. [Snapshot A](../data/docs/A/ready/landing-zone/design-area/multi-tenant/considerations-recommendations.md)

Excluding these cases on both sides leaves 27 changed questions. Baseline coverage is 74.1% and guarded coverage is 75.9% (paired 95% interval -9.3 to +13.0 percentage points). The increase remains uncertain. The standard-question regression is unaffected. The baseline decision holds. This is a post-hoc sensitivity check. A fresh quality claim for changed guidance needs revised references and a new evaluation version.

## Evidence

- [Launch rules and original predictions](adlc/gate.md)
- [Original scorecard](../reports/runs/m3-launch-decision.json)
- [Semantic rescore](../reports/runs/m3-fact-v2.json)
- [Grader validation](../reports/runs/fact-v2-validation.json)
- [Untouched confirmation](../reports/runs/fact-v2-unseen.json)
- [Incident measurements](../reports/runs/m5-scenario.json)
- [Meaning-based rescore after the document refresh](../reports/runs/m5-knowledge-facts.json)
- [Wrong-refusal fixes](../reports/runs/m8-refusal-decision.json)
- [Fault drill](../reports/runs/m4-fault-drill.json)
- [Evidently measurements](../reports/runs/m5-evidently.json)
