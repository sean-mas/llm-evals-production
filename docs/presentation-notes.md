# Presentation notes

One section per slide. The numbers are on the slides, which are generated from the recorded runs.

## 1 · My AI assistant failed its launch check

I built an assistant that answers questions from Microsoft’s public Azure guidance. I wanted to show how a team decides whether it is good enough to release, and what to do when something changes later. The short version: it failed, I found out the test was wrong, and I had to prove that before changing the score.

## 2 · What this project is for

I built this to show how I evaluate an AI system from start to finish. The assistant is only the example. I break it into parts, set the pass marks first, and check that my tests can be trusted. Then I change things, measure again and decide by the rule. Some results are bad. I left them in, because they show the process working.

## 3 · Test each part, so a failure has an address

A question goes through search, a decision to answer or refuse, and a cited answer. Each part has its own check and a minimum I wrote down first. Three checks passed. One failed clearly: the required facts seemed to be missing.

## 4 · Correct answers were scoring zero

Take question n-017. The assistant correctly says both resource groups are locked during a move. It scored zero because it used different words. The tempting fix is to lower the minimum. I kept the minimum and replaced the scorer.

## 5 · I tested the new scorer before trusting it

Changing a test after failing it looks suspicious, so the new scorer had to earn its place. I set its pass mark first and tested it on separate examples with paraphrases, missing facts and contradictions. Four versions failed and are still in the repository. The fifth passed, then held up on examples it had never seen. The sets are small.

## 6 · Same answers, better measurement

Nothing about the assistant changed between the grey and blue bars. Only the measurement did. The same thing happened again after the documentation change, which is why both are here.

## 7 · I check the AI grader against my own labels

An AI grader needs its own test. Agreement sounds good until you see that a grader which approves everything scores almost the same, because most answers are good. The useful question is how many bad answers it lets through. I only had three bad ones, so this is a minimum check. In my separate study of AI judges, three judges missed most of the problems human experts had flagged.

## 8 · After launch, the documentation changed

I used two real versions of the documentation. With both in the search index, most answers cited outdated pages. Removing the old pages fixed that, and fact coverage was above the release floor. The rise in coverage between the two setups is uncertain with 30 questions, so I only claim the citation fix.

## 9 · I wrote predictions first. Several were wrong.

Writing predictions down stops me from explaining results after the fact. I expected cheaper search to be blocked, and it held up better than I thought. I expected a different grader to be more generous, and the averages did not move, although individual verdicts did. The cheaper model result comes from an earlier comparison, so that prediction was partly informed.

## 10 · My launch questions were too tidy

A wrong refusal means the assistant says “not in the docs” when the answer is there. My launch questions were well written, so this looked like a small problem. Then I tested short, casual questions, the way busy people type. The assistant refused about a third of them. The lesson: test questions should sound like real users.

## 11 · I tried two fixes and shipped neither

Before running anything I wrote down my limit: a fix may answer at most one more off-topic question than before. Fix one let weaker search results through. Fix two gave those cases to the model with a stricter prompt. Both answered far more real questions. Both also started answering things they should refuse. Asked when our Microsoft contract runs out, the second fix answered with general guidance about a different agreement. A confident wrong answer is worse than a refusal, so I kept the old version.

If someone asks whether the limit was too strict: maybe. That is a product decision, and I would change it before the next test, never after seeing the result.

## 12 · What I can’t claim yet

Three honest gaps. Traffic is simulated. My labels contain only three bad answers, so the grader check is thin. And the wrong refusals are measured but not fixed. My next try would add a separate step that asks “is this about our documentation at all?” before answering, tested on new questions. I also rejected an earlier prompt change, and an audit found [three wrong reference answers](results.md#reference-quality-audit) I had approved. Both are in the results.
