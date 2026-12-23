"""Hybrid search: BM25 keyword leg + dense vector leg (Qdrant), fused, then a cross-encoder reranker.

Models are loaded lazily and can be swapped for fakes in tests (see `Encoders`). Every result keeps
the ranks from each leg so a trace shows why a chunk was picked.
"""

import hashlib
import json
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np
from qdrant_client import QdrantClient, models
from rank_bm25 import BM25Okapi

from llm_evals.chunking import Chunk, chunk_snapshot
from llm_evals.config import ROOT, localhost_service

STORAGE = ROOT / "storage"
TOKEN = re.compile(r"[a-z0-9][a-z0-9\-_.]*")

Embed = Callable[[Sequence[str]], np.ndarray]
Rerank = Callable[[str, Sequence[str]], list[float]]


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


@dataclass
class Encoders:
    """The two neural parts. Real models by default; tests pass small fakes."""

    embed: Embed
    rerank: Rerank
    embedder_name: str
    reranker_name: str

    @classmethod
    def load(cls, embedder: str, reranker: str) -> "Encoders":
        from sentence_transformers import CrossEncoder, SentenceTransformer

        emb = SentenceTransformer(embedder)
        rr = CrossEncoder(reranker)
        return cls(
            embed=lambda texts: emb.encode(list(texts), normalize_embeddings=True, batch_size=32),
            rerank=lambda q, docs: [float(s) for s in rr.predict([(q, d) for d in docs])],
            embedder_name=embedder,
            reranker_name=reranker,
        )


@dataclass
class Hit:
    chunk: Chunk
    keyword_rank: int | None = None
    vector_rank: int | None = None
    fused: float = 0.0
    rerank_score: float | None = None
    current: bool = True

    def to_trace(self) -> dict:
        return {
            "id": self.chunk.id,
            "title": self.chunk.title,
            "section": self.chunk.section,
            "snapshot": self.chunk.snapshot,
            "current": self.current,
            "keyword_rank": self.keyword_rank,
            "vector_rank": self.vector_rank,
            "rerank_score": None if self.rerank_score is None else round(self.rerank_score, 3),
        }


@dataclass
class SearchResult:
    hits: list[Hit]  # final, in order
    candidates: int
    reranked: bool
    notes: list[str] = field(default_factory=list)


def _client() -> QdrantClient:
    url = os.getenv("QDRANT_URL")
    if url and not localhost_service(url):
        raise ValueError("QDRANT_URL must point to the local Docker service")
    return QdrantClient(url=url) if url else QdrantClient(":memory:")


class Index:
    """Chunks of one or more snapshots, searchable by keyword and by vector."""

    def __init__(self, config: dict, encoders: Encoders, client: QdrantClient | None = None):
        self.config = config
        self.encoders = encoders
        self.current = config["docs"]["current"]
        ch = config["chunking"]
        self.chunks: list[Chunk] = [
            c
            for s in config["docs"]["snapshots"]
            for c in chunk_snapshot(s, ch["max_words"], ch["min_words"])
        ]
        self.bm25 = BM25Okapi([tokenize(f"{c.title} {c.section} {c.text}") for c in self.chunks])
        self.client = client or _client()
        self.collection = "docs_" + self._key()
        self._ensure_vectors()

    def _key(self) -> str:
        spec = {
            "snapshots": self.config["docs"]["snapshots"],
            "chunking": self.config["chunking"],
            "embedder": self.encoders.embedder_name,
        }
        return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:10]

    def _ensure_vectors(self) -> None:
        if self.client.collection_exists(self.collection):
            if self.client.count(self.collection).count == len(self.chunks):
                return
            self.client.delete_collection(self.collection)
        vectors = self._embeddings()
        self.client.create_collection(
            self.collection,
            vectors_config=models.VectorParams(size=vectors.shape[1], distance=models.Distance.COSINE),
        )
        self.client.upload_points(
            self.collection,
            [models.PointStruct(id=i, vector=v.tolist(), payload={"i": i}) for i, v in enumerate(vectors)],
            batch_size=256,
        )

    def _embeddings(self) -> np.ndarray:
        """Embed every chunk once; cached on disk by content hash."""
        texts = [f"{c.title}\n{c.section}\n{c.text}" for c in self.chunks]
        digest = hashlib.sha256(("\x00".join(texts) + self.encoders.embedder_name).encode()).hexdigest()[:16]
        cache = STORAGE / "embeddings" / f"{digest}.npy"
        if cache.exists():
            return np.load(cache)
        vectors = np.asarray(self.encoders.embed(texts), dtype=np.float32)
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, vectors)
        return vectors

    def keyword(self, query: str, n: int) -> list[int]:
        scores = self.bm25.get_scores(tokenize(query))
        order = np.argsort(-scores)[:n]
        return [int(i) for i in order if scores[i] > 0]

    def vector(self, query: str, n: int) -> list[int]:
        q = np.asarray(self.encoders.embed([query]), dtype=np.float32)[0]
        points = self.client.query_points(self.collection, query=q.tolist(), limit=n).points
        return [int(p.payload["i"]) for p in points]

    def search(self, query: str) -> SearchResult:
        cfg = self.config["search"]
        notes = []
        hits: dict[int, Hit] = {}
        legs = []
        if cfg["keyword"]:
            legs.append(("keyword_rank", self.keyword(query, cfg["candidates"])))
        if cfg["vector"]:
            legs.append(("vector_rank", self.vector(query, cfg["candidates"])))
        for attr, ids in legs:
            for rank, i in enumerate(ids, start=1):
                hit = hits.setdefault(i, Hit(self.chunks[i], current=self.chunks[i].snapshot == self.current))
                setattr(hit, attr, rank)
                hit.fused += 1.0 / (cfg["rrf_k"] + rank)
        fused = sorted(hits.values(), key=lambda h: -h.fused)[: cfg["candidates"]]
        rr = self.config["reranker"]
        reranked = False
        if rr["enabled"] and fused:
            scores = self.encoders.rerank(query, [f"{h.chunk.section}\n{h.chunk.text}" for h in fused])
            for hit, score in zip(fused, scores, strict=True):
                hit.rerank_score = score
            fused.sort(key=lambda h: -(h.rerank_score or 0.0))
            reranked = True
        if not legs:
            notes.append("no search leg enabled")
        return SearchResult(hits=fused[: rr["top_n"]], candidates=len(hits), reranked=reranked, notes=notes)
