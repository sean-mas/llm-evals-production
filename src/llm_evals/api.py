"""HTTP API: POST /ask, GET /health. Start with `evals serve`."""

from functools import lru_cache

from fastapi import FastAPI
from pydantic import BaseModel

from llm_evals import system_config
from llm_evals.assistant import Assistant
from llm_evals.retrieval import Encoders, Index
from llm_evals.tracing import Tracer

app = FastAPI(title="Landing zone assistant", version="1")


class Question(BaseModel):
    question: str


@lru_cache(maxsize=1)
def assistant() -> Assistant:
    config = system_config.load()
    encoders = Encoders.load(config["embedder"]["model"], config["reranker"]["model"])
    return Assistant(config, Index(config, encoders), Tracer())


@app.get("/health")
def health() -> dict:
    a = assistant()
    return {
        "status": "ok",
        "config": a.config["name"],
        "fingerprint": a.fingerprint,
        "traces": a.tracer.enabled,
    }


@app.post("/ask")
def ask(q: Question) -> dict:
    a = assistant()
    answer = a.ask(q.question)
    a.tracer.flush()
    return answer.to_dict()
