"""The assistant: search → rerank → evidence gate → prompt → model → citation check.

`Assistant.ask` returns an `Answer` holding everything needed to evaluate each part afterwards
(retrieved chunks with their ranks and scores, the prompt version, the model reply, the status),
and sends the same steps to Langfuse as one trace.
"""

import re
import time
from dataclasses import asdict, dataclass, field

from llm_evals import llm
from llm_evals.config import ROOT
from llm_evals.retrieval import Hit, Index
from llm_evals.system_config import fingerprint
from llm_evals.tracing import Tracer

NO_ANSWER = "NOT IN THE DOCS"
# Models differ: gpt-oss writes 【S2】, Gemini groups them as [S1, S3]. All count.
CITATION_GROUP = re.compile(r"[\[【]([^\]】]*S\d+[^\]】]*)[\]】]")
SOURCE_NUMBER = re.compile(r"S(\d+)")
PROMPTS = ROOT / "prompts"


@dataclass
class Answer:
    question: str
    status: str  # answered | abstained | rejected
    text: str
    reason: str
    sources: list[dict] = field(default_factory=list)
    cited: list[int] = field(default_factory=list)
    retrieval: dict = field(default_factory=dict)
    generator: dict | None = None
    config: str = ""
    latency_s: float = 0.0
    trace_id: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def render_prompt(version: str, question: str, hits: list[Hit]) -> str:
    template = (PROMPTS / f"{version}.md").read_text()
    sources = "\n\n".join(
        f"[S{n}] {h.chunk.title} — {h.chunk.section}\n{h.chunk.text}" for n, h in enumerate(hits, start=1)
    )
    return template.format(sources=sources, question=question)


def check_citations(text: str, n_sources: int, strict: bool = True) -> tuple[str, str, list[int]]:
    """Status, reason and cited source numbers for a model reply."""
    if text.strip().upper().startswith(NO_ANSWER):
        return "abstained", "model: not in the docs", []
    cited = sorted({int(n) for group in CITATION_GROUP.findall(text) for n in SOURCE_NUMBER.findall(group)})
    if not cited:
        return "rejected", "no citation", cited
    invalid = [n for n in cited if not 1 <= n <= n_sources]
    if strict and invalid:
        return "rejected", f"cites sources that were not retrieved: {invalid}", cited
    return "answered", "ok", cited


def generate(gen: dict, prompt: str) -> llm.Reply:
    """Primary model first; a backup from config only when the primary's daily quota is used up."""
    names = [gen["model"], *gen.get("backup", [])]
    for i, name in enumerate(names):
        try:
            return llm.complete(
                name,
                [{"role": "user", "content": prompt}],
                temperature=gen["temperature"],
                max_tokens=gen["max_tokens"],
                extra=gen.get("extra"),
            )
        except llm.QuotaExhausted:
            if i == len(names) - 1:
                raise
    raise AssertionError("unreachable")


class Assistant:
    def __init__(self, config: dict, index: Index, tracer: Tracer | None = None):
        self.config = config
        self.index = index
        self.tracer = tracer or Tracer(enabled=False)
        self.fingerprint = fingerprint(config)

    def ask(self, question: str, tags: list[str] | None = None) -> Answer:
        start = time.perf_counter()
        cfg = self.config
        meta = {"config": cfg["name"], "fingerprint": self.fingerprint}
        with self.tracer.observe("ask", as_type="agent", input={"question": question}, metadata=meta) as root:
            with self.tracer.observe("search", as_type="retriever", input={"query": question}) as obs:
                result = self.index.search(question)
                hits = result.hits
                retrieval = {
                    "candidates": result.candidates,
                    "reranked": result.reranked,
                    "hits": [h.to_trace() for h in hits],
                    "notes": result.notes,
                }
                obs.update(output=retrieval)
            sources = [
                {"n": n, "id": h.chunk.id, "title": h.chunk.title, "url": h.chunk.url, "current": h.current}
                for n, h in enumerate(hits, start=1)
            ]
            top = hits[0].rerank_score if hits and hits[0].rerank_score is not None else None
            threshold = cfg["gate"]["min_score"]
            retrieval["gate"] = {"top_score": top, "threshold": threshold}
            prompt_version = cfg["prompt"]["version"]
            weak = top is not None and top < threshold
            # Optional second look: weak evidence gets a stricter prompt instead of an instant refusal.
            second = cfg["gate"].get("second_look")
            if weak and second and top >= second["min_score"]:
                weak, prompt_version = False, second["prompt"]
                retrieval["gate"]["second_look"] = prompt_version
            if not hits or weak:
                answer = Answer(
                    question, "abstained", NO_ANSWER, "gate: weak evidence", sources, [], retrieval
                )
            else:
                gen = cfg["generator"]
                prompt = render_prompt(prompt_version, question, hits)
                with self.tracer.observe(
                    "generate",
                    as_type="generation",
                    model=gen["model"],
                    input=prompt,
                    model_parameters={"temperature": gen["temperature"], "max_tokens": gen["max_tokens"]},
                    metadata={"prompt_version": prompt_version},
                ) as obs:
                    reply = generate(gen, prompt)
                    obs.update(
                        output=reply.text,
                        usage_details={"input": reply.prompt_tokens, "output": reply.completion_tokens},
                        metadata={
                            "cached": reply.cached,
                            "served_model": reply.model,
                            "served_by": reply.served_by,
                            "backup_used": reply.served_by != gen["model"],
                        },
                    )
                status, reason, cited = check_citations(reply.text, len(hits), cfg["citations"]["strict"])
                answer = Answer(
                    question, status, reply.text, reason, sources, cited, retrieval, reply.to_dict()
                )
            answer.config = self.fingerprint
            answer.latency_s = round(time.perf_counter() - start, 3)
            answer.trace_id = getattr(root, "trace_id", None)
            root.update(output={"status": answer.status, "text": answer.text, "reason": answer.reason})
            if self.tracer.enabled:
                root.score_trace(name="status", value=answer.status, data_type="CATEGORICAL")
                cites_old = any(not sources[n - 1]["current"] for n in answer.cited if 1 <= n <= len(sources))
                root.score_trace(name="cites_superseded", value=float(cites_old), data_type="BOOLEAN")
        return answer
