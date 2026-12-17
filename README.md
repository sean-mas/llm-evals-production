# LLM evals in production: a landing zone assistant under drift

[![CI](https://github.com/sean-mas/llm-evals-production/actions/workflows/ci.yml/badge.svg)](https://github.com/sean-mas/llm-evals-production/actions/workflows/ci.yml)

A production-style RAG assistant for the Azure landing zone guidance, launched against a written quality bar and then put through six simulated weeks of change: new users, a docs refresh, a cheaper config, a model swap and a new grader. For each change the repo shows how to **detect** it, **locate** the broken part, **fix** it and **prove** the fix.

> Work in progress (M1). Results and the evaluation story arrive with later milestones.

## Quick start

```bash
cp .env.example .env          # add GEMINI_API_KEY and GROQ_API_KEY (free tiers)
docker compose up -d          # Langfuse on http://localhost:3200, Qdrant on 6333
uv sync
uv run evals index            # chunk, embed and load docs snapshot A
uv run evals ask "Which management groups sit under Platform?"
```

Each question becomes one trace in Langfuse (search, rerank, gate, generation, citation check). Log in with `LANGFUSE_INIT_USER_EMAIL` / `LANGFUSE_INIT_USER_PASSWORD` from `.env`.

Inspired by an assistant I built at a previous job for our Azure landing zone. This one is rebuilt from public Microsoft docs only; no internal material is used. Docs © Microsoft and contributors, CC BY 4.0, see [NOTICE.md](NOTICE.md).
