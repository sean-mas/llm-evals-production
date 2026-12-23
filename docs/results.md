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
| W2 · Stale documents | Superseded passages appeared in 97% of changed-question retrievals. Stale citations 67% → 0% after removing stale pages. Snapshot-B phrase coverage 35.0% → 43.9%. |
| W3 · Search config | Recall 94% → 90%. The recall gate did not block this variant. Review ranking and run answer checks before promoting it. |
| W4 · Generator swap | Dev phrase coverage 91.2% → 78.1% on 16 paired cases. The interval includes zero. |
| W5 · Grader swap | Real swap agreement 90% → 90%. The alternative judge recorded 0 false passes and changed 2 individual verdicts. |

The fault replay classified 20/20 scripted cases with 0 false alarms. It checks single-fault wiring against recorded traffic. It does not estimate production detection performance.

## Follow-up · Keep the baseline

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
- [Fault drill](../reports/runs/m4-fault-drill.json)
- [Evidently measurements](../reports/runs/m5-evidently.json)
