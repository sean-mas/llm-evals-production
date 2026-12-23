# Fixing wrong refusals: the rule, written first

Status: committed before any search or model run on the new questions.

## The weakness

The launch run refused 12 of 150 answerable questions. The evidence threshold stopped 9 of them before the model saw any text, and in 7 of those the right page had been found. The threshold was a default that had never been tuned.

## The change

Only `gate.min_score` moves. Search, prompt and model stay the same. The model can still reply that the answer is not in the docs.

## Three question sets, three jobs

| Set | Size | Job |
|---|---|---|
| [Practice](../../data/dev/refusal-practice.json) | 45 answerable, 25 off-topic | Choose the threshold |
| [Unseen test](../../data/dev/refusal-test.json) | 60 answerable, 30 off-topic | Prove the change, run once |
| Launch set | 150 answerable, 30 off-topic | Check that nothing else broke |

The new questions are short and casual, because that is how the wrongly refused launch questions looked. Practice and test use different pages. The launch set exposed the weakness, so an improvement there is expected and does not count as proof.

## Choosing the threshold

Options: 0 (today), -1, -2, -3, -4, -5, -6, -8 and no threshold. On the practice set, drop every option that answers more than one additional off-topic question compared with today. From the rest, take the one that answers the most answerable questions. On a tie, take the strictest.

## Passing

All of these must hold for the chosen threshold compared with 0.

1. Unseen test: fewer answerable questions are refused, and the paired 95% bootstrap interval excludes zero.
2. Unseen test: fact coverage by meaning rises, and the paired 95% interval excludes zero.
3. Unseen test: at most one additional off-topic question is answered, and at least 80% are still refused.
4. Unseen test: at least 85% of the claims in the newly given answers are supported by their sources.
5. Launch set: fact coverage does not fall, at least 80% of off-topic questions are refused, and claim support stays at 85% or more.

If any check fails, the threshold stays at 0 and the result is published anyway.

---

# Attempt 1 result: rejected

Check 3 failed on the unseen test. The looser threshold answered more real questions, but it also answered 5 of 30 off-topic questions instead of 1. The rule allowed one more. The threshold stays at 0, and the launch set was not run. Numbers: `reports/runs/m8-refusal-decision.json`.

What it taught us: the score cannot separate a casual question from a question the docs do not cover. The prompt has to do that.

# Attempt 2: a second look, rule written before its test

Status: committed before any search or model run on the fresh questions.

**The change.** Questions with strong evidence keep the same prompt and answer. Questions with weak evidence, refused outright today, are sent to the model with a stricter prompt ([answer_v3.md](../../prompts/answer_v3.md)). It must first decide whether the sources answer the question at all. Only questions refused today can change.

**Tuning.** The practice set and the first test set are both used up, so both are now tuning data. The same selection rule picks the lowest score that still gets a second look.

**Proof.** [60 answerable and 38 off-topic questions](../../data/dev/refusal-fresh.json), written by a separate Claude agent that saw only documentation passages, not this fix. Two of its 40 off-topic questions repeated tuning questions and were removed before any run. Run once.

**Passing.** The same five checks as attempt 1, unchanged, with the fresh set in place of the unseen test. If any fails, the assistant stays as it is and the result is published anyway. There is no third attempt on these questions.

# Attempt 2 result: rejected

Check 3 failed again. The second look answered nearly every real question, but it answered 6 of 38 off-topic questions where the assistant had answered none. At least 80% were still refused, so the launch minimum alone would have allowed it. The stricter limit of one more did not.

The launch questions were answered before this result was reviewed. Fact coverage and claim support were not graded, because the free daily grader quota ran out and no score could turn a failed check into a pass. The assistant stays as it is. A third attempt needs new questions and its own rule.

The order of rule, choice and test is visible in the commits of the pull request that added this file.
