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
