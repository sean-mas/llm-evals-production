# Log

Append-only. One entry per run, decision or surprise: date, milestone, what was intended, what happened, which box moved (retriever, generator, answer, model, grader), next step.

## 2026-12-17 · M0 · repo, corpus, stack

- **Intent:** own repo, ADLC docs, a pinned docs corpus, the Langfuse stack.
- **Done:** package `llm_evals`, CLI `evals config` and `evals snapshot`, CI (tests + compose check), CLAUDE.md with a drift test.
- **Licence check:** `MicrosoftDocs/cloud-adoption-framework` is CC-BY-4.0 (GitHub API, LICENSE file); code samples MIT. Credit in `NOTICE.md`.
- **Corpus:** snapshot A (e06616c02, 2024-08-30): 122 pages, about 146k words. Snapshot B (0b1ab7ca7, 2026-12-16): 101 pages, about 126k words. 27 removed, 6 added, 93 changed, 2 unchanged.
- **Surprise:** the drift is bigger than planned. Besides the Terraform page (removed when AVM became the default), Azure AD pages were renamed to Microsoft Entra and whole sections (`enterprise-scale/`, `azure-best-practices/` naming and subscriptions pages) were removed or moved. Good for W2; the version-sensitive slice will be drawn from the diff.
- **Box moved:** none (no model yet).
- **Next:** M1.
