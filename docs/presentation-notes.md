# Presentation notes

One section per slide. The numbers are on the slides, which are generated from the recorded runs.

## 1 · My AI assistant failed its launch check

I built an assistant that answers questions from Microsoft’s public Azure guidance. I wanted to show how a team decides whether it is good enough to release, and what to do when something changes later. The short version: it failed, I found out the test was wrong, and I had to prove that before changing the score.

## 2 · Test each part, so a failure has an address

A question goes through search, a decision to answer or refuse, and a cited answer. Each part has its own check and a minimum I wrote down first. Three checks passed. One failed clearly: the required facts seemed to be missing.

## 3 · Correct answers were scoring zero

Take question n-017. The assistant correctly says both resource groups are locked during a move. It scored zero because it used different words. The tempting fix is to lower the minimum. I kept the minimum and replaced the scorer.

## 4 · I tested the new scorer before trusting it

Changing a test after failing it looks suspicious, so the new scorer had to earn its place. I set its pass mark first and tested it on separate examples with paraphrases, missing facts and contradictions. Four versions failed and are still in the repository. The fifth passed, then held up on examples it had never seen. The sets are small.

## 5 · Same answers, better measurement

Nothing about the assistant changed between the grey and blue bars. Only the measurement did. The same thing happened again after the documentation change, which is why both are here.

## 6 · I check the AI grader against my own labels

An AI grader needs its own test. Agreement sounds good until you see that a grader which approves everything scores almost the same, because most answers are good. The useful question is how many bad answers it lets through. I only had three bad ones, so this is a minimum check. In my separate study of AI judges, three judges missed most of the problems human experts had flagged.

## 7 · After launch, the documentation changed

I used two real versions of the documentation. With both in the search index, most answers cited outdated pages. Removing the old pages fixed that, and fact coverage was above the release floor. The rise in coverage between the two setups is uncertain with 30 questions, so I only claim the citation fix.

## 8 · I wrote predictions first. Several were wrong.

Writing predictions down stops me from explaining results after the fact. I expected cheaper search to be blocked, and it held up better than I thought. I expected a different grader to be more generous, and the averages did not move, although individual verdicts did. The cheaper model result comes from an earlier comparison, so that prediction was partly informed.

## 9 · I rejected my own improvement

I wrote a new prompt to improve answers about changed documentation. The gain was small and uncertain, and other answers got slightly worse. My launch rules alone would have allowed it. For an optional change I asked for more: a clear gain and no losses. That stricter rule came later and I say so in the results.

## 10 · What this does and does not show

Traffic is simulated and there are no real users. The grader check is small. A later audit found [three wrong reference answers](results.md#reference-quality-audit) that I had approved. Removing them did not change the decision to keep the original prompt. Next I would label more bad answers and use the meaning-based scorer for the cheaper model too.
