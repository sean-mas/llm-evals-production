# Intent

Status: **approved 2026-12-17** (owner chose the picks in round 4). Changes after approval go in a new dated section, never an edit.

## Goal

Show how to evaluate and troubleshoot a production AI system when something changes. The system is a realistic RAG assistant for the Azure landing zone guidance (Cloud Adoption Framework, "Ready" section). It is launched against a written quality bar, then put through six simulated weeks of change: new kinds of users, a docs refresh, a cheaper config, a model swap and a new grader.

For every change the repo answers four questions, part by part (retriever, generator, answer, model, grader):

1. **Detect:** which signal noticed it, online (no labels) or offline (labelled test set)?
2. **Locate:** which part broke?
3. **Fix:** what is the smallest change to that part?
4. **Prove:** did the fix work, and did nothing else get worse?

## Who it is for

- **Hiring managers and AI engineers reading the portfolio:** how the owner thinks about AI evals and production troubleshooting, with numbers from code.
- **A platform team (the imagined users):** short, cited answers about landing zone design, or "not in the docs".
- **The owner:** the story behind a CV line. At a previous job the owner built a RAG assistant on the company's internal landing zone setup; this repo rebuilds the idea from **public Microsoft docs only**. No internal material is used.

## Success

- The launch check passes (or the repo shows what was fixed to make it pass).
- Every injected fault is either caught by the check meant for it or reported as a blind spot.
- The blind drill score and false-alarm rate come from runs, whatever they turn out to be.
- Anyone can clone the repo, run `docker compose up` and reproduce every number (replay mode needs no API keys).

## Non-goals

- Making the numbers look good. Bars and predictions are written before the runs.
- Fine-tuning. The model box is tested with a model swap.
- Paid services. Free tiers only (Google AI Studio, Groq, optional Cloudflare); everything else is local.

## Constraints

- Docs are CC BY 4.0 (MicrosoftDocs/cloud-adoption-framework); credit in `NOTICE.md`. Not branded as Microsoft's.
- Test questions drafted by an LLM are only used after a human check of 30 (owner).
- The judge is a different model family from the generator and is checked against 20 owner labels.
