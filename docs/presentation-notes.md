# Presentation notes

## 1 · Can we release the assistant?

This project rebuilds the idea behind an Azure landing zone assistant using Microsoft’s public Cloud Adoption Framework. I wanted to show how a team decides whether an answer is reliable enough to release and what to inspect when that answer changes. The recorded run uses 180 questions across ordinary requests, changed guidance and questions outside the scope. The scorecard records the actual verdict.

## 2 · Make each failure visible

Walk one question through the system. It searches a keyword and vector index, reranks the candidates and stops if the evidence is weak. The model answers with numbered citations, and the app checks that those IDs point to retrieved passages. We measure retrieval, refusal, citation validity, claim support and completeness independently because each failure needs a different fix.

## 3 · The first gate caught a real measurement problem

The assistant passed several checks while key-fact coverage failed. Some answers omitted required information. Others expressed it in words the phrase rules missed. The semantic experiment preserves the original scorecard and reruns the same recorded answers, so a change in the number reflects a different measuring method. A better measured score does not imply the underlying responses improved.

## 4 · Validate the scorer before using it

The test fixture separates correct paraphrases from missing information and contradictions. Early graders gave credit for wording that matched a rule while ignoring an exception that violated it. The final version labels each required fact separately and checks exclusive claims for explicit counterexamples. The examples are deliberately targeted and small. They help reject bad implementations and leave uncertainty about behavior in live traffic.

## 5 · Track a change in what users ask

The traffic replay changes how often users ask out-of-scope questions. The assistant stays fixed. We can see refusals rise and the reranker scores shift without a system change. In a real incident I would inspect a fresh sample of those questions and check whether the team wants to expand coverage. Lowering the evidence threshold first could trade refusals for unsupported answers.

## 6 · Trace stale evidence back to the index

Two pinned snapshots model a documentation refresh. Keeping the superseded pages in the index exposes the generator to old recommendations, even though the newer pages are also present. The controlled comparison retains the same B targets and changes the indexed snapshot set. Review both retrieval and citations before assigning a cause.

## 7 · Compare changes on identical cases

The ranking variant drops the reranker and changes chunk size. Its recall change was smaller than predicted, so that check did not block it. The generator comparison comes from a small shared development set. The judge comparison uses the same owner-reviewed answers and shows how two graders can have the same aggregate agreement while disagreeing on individual questions. Inspect disagreements and uncertainty before promoting a change.

## 8 · Keep the baseline when the trade-off fails

The guarded prompt recovered some required facts on changed-document questions. Standard coverage and overall claim support fell, so we kept the baseline. The claim audit covers all 138 delivered answers per version. The scorecard also shows the changed-document slice separately. The reviewer can clone the repository, inspect the frozen inputs and regenerate the scorecards with no provider keys. For a live investigation the optional Docker stack exposes the traces and the traffic report helps focus attention. The private release record distinguishes measured runs, synthetic faults and incomplete checks, so a reader can follow the evidence behind each decision.

A final audit found [three reference errors](results.md#reference-quality-audit) in the changed-document questions. Excluding them from both runs still left an uncertain improvement on that slice and the same regression on standard questions. The original measurements remain available.
