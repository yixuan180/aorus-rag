"""Hand-written retrieval: BM25 + flat cosine vector index + RRF fusion.

The corpus is small (~25 chunks), so an exact flat index is both the fastest
and the most accurate choice; IVF/HNSW would add code and recall loss for no
gain. The VectorIndex still supports metadata masks and save/load so it can
grow to multiple products.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from .chunker import Chunk
from .glossary import expand_query
from .textnorm import tokenize


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(d) for d in docs]
        self.len = np.array([len(d) for d in docs], dtype=np.float32)
        self.avgdl = float(self.len.mean()) if len(docs) else 0.0
        df: Counter = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, q: list[str]) -> np.ndarray:
        out = np.zeros(len(self.docs), dtype=np.float32)
        for i, d in enumerate(self.docs):
            s = 0.0
            for t in q:
                tf = d.get(t)
                if not tf:
                    continue
                denom = tf + self.k1 * (1 - self.b + self.b * self.len[i] / self.avgdl)
                s += self.idf[t] * tf * (self.k1 + 1) / denom
            out[i] = s
        return out


class VectorIndex:
    def __init__(self, dim: int):
        self.dim = dim
        self.mat = np.zeros((0, dim), dtype=np.float32)

    def add(self, vecs: np.ndarray) -> None:
        self.mat = np.vstack([self.mat, vecs.astype(np.float32)])

    def search(self, q: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
        sims = self.mat @ q.astype(np.float32)
        if mask is not None:
            sims = np.where(mask, sims, -np.inf)
        return sims

    def save(self, path: Path) -> None:
        np.save(path, self.mat)

    @classmethod
    def load(cls, path: Path) -> "VectorIndex":
        m = np.load(path)
        vi = cls(m.shape[1])
        vi.mat = m
        return vi


@dataclass
class Hit:
    chunk: Chunk
    score: float          # fused RRF score
    bm25: float
    dense: float
    rank: int


@dataclass
class SearchResult:
    hits: list[Hit]
    filtered_out: list[tuple[str, str]] = field(default_factory=list)  # (chunk_id, reason)
    abstain: bool = False
    abstain_reason: str = ""


class HybridRetriever:
    """BM25 + dense with Reciprocal Rank Fusion.

    `pre_filter(meta) -> bool` is applied as a *mask before ranking*
    (retrieval-stage scope control), `post_filter(chunk) -> (ok, reason)` is a
    content scan on the candidates.
    """

    def __init__(self, chunks: list[Chunk], embedder, rrf_k: int = 60,
                 min_bm25: float = 1.0, min_dense: float = 0.12, mode: str = "hybrid"):
        self.chunks = chunks
        self.embedder = embedder.fit([c.text for c in chunks])
        self.bm25 = BM25([tokenize(c.text) for c in chunks])
        vecs = self.embedder.embed([c.text for c in chunks])
        self.vindex = VectorIndex(vecs.shape[1])
        self.vindex.add(vecs)
        self.rrf_k = rrf_k
        self.min_bm25, self.min_dense = min_bm25, min_dense
        self.mode = mode  # hybrid | bm25 | dense  (ablation)

    def search(self, query: str, k: int = 4,
               pre_filter: Callable[[dict], bool] | None = None,
               post_filter: Callable[[Chunk], tuple[bool, str]] | None = None) -> SearchResult:
        q_exp = expand_query(query)
        mask = np.array([pre_filter(c.meta) if pre_filter else True for c in self.chunks])
        filtered = [(c.id, "scope:metadata") for c, m in zip(self.chunks, mask) if not m]

        bm = self.bm25.scores(tokenize(q_exp))
        bm = np.where(mask, bm, -np.inf)
        dn = self.vindex.search(self.embedder.embed([q_exp])[0], mask)

        def ranks(s: np.ndarray) -> np.ndarray:
            order = np.argsort(-s, kind="stable")
            r = np.empty_like(order)
            r[order] = np.arange(len(s))
            return r

        rb, rd = ranks(bm), ranks(dn)
        w_b, w_d = {"hybrid": (1, 1), "bm25": (1, 0), "dense": (0, 1)}[self.mode]
        fused = np.where(mask, w_b / (self.rrf_k + rb + 1) + w_d / (self.rrf_k + rd + 1), -np.inf)
        # 平手時用向量相似度決定，不再依原始資料順序
        order = [i for i in np.lexsort((-dn, -fused)) if mask[i]]

        hits: list[Hit] = []
        for i in order:
            c = self.chunks[i]
            if post_filter:
                ok, why = post_filter(c)
                if not ok:
                    filtered.append((c.id, why))
                    continue
            hits.append(Hit(c, float(fused[i]), float(bm[i]), float(dn[i]), len(hits) + 1))
            if len(hits) >= k:
                break

        res = SearchResult(hits=hits, filtered_out=filtered)
        if not hits:
            res.abstain, res.abstain_reason = True, "no_allowed_chunks"
        elif hits[0].bm25 < self.min_bm25 and hits[0].dense < self.min_dense:
            res.abstain, res.abstain_reason = True, "low_relevance"
        return res

    # persistence (chunks + vectors) so the index is built once
    def save(self, d: Path) -> None:
        d.mkdir(parents=True, exist_ok=True)
        (d / "chunks.json").write_text(json.dumps([c.to_dict() for c in self.chunks], ensure_ascii=False, indent=1), encoding="utf-8")
        self.vindex.save(d / "vectors.npy")
        (d / "meta.json").write_text(json.dumps({"embedder": self.embedder.name, "n": len(self.chunks)}), encoding="utf-8")
