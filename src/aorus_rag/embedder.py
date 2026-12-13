"""Embedding back-ends.

* HashedNgramEmbedder - pure Python/numpy, no model download. Character
  n-grams (CJK 1-3, latin word + char-trigram) hashed into a fixed space with
  sublinear TF and IDF learned on the corpus. Deterministic; used in tests,
  CI and as the default when no GGUF embedding model is configured.
* LlamaCppEmbedder - any GGUF embedding model through llama.cpp (default
  bge-m3, multilingual, good on zh/en mixed). Runs with n_gpu_layers=0 so it
  costs **zero VRAM**: the corpus is ~25 chunks and a query is one forward pass
  of a 568M encoder, ~20-60 ms on CPU.
"""
from __future__ import annotations

import math
import zlib
from collections import Counter

import numpy as np

from .textnorm import char_ngrams


class HashedNgramEmbedder:
    name = "hashed-ngram-2048"

    def __init__(self, dim: int = 2048):
        self.dim = dim
        self.idf: np.ndarray | None = None

    def _raw(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        for f, c in Counter(char_ngrams(text)).items():
            h = zlib.crc32(f.encode()) % self.dim
            v[h] += 1.0 + math.log(c)
        return v

    def fit(self, texts: list[str]) -> "HashedNgramEmbedder":
        df = np.zeros(self.dim, dtype=np.float32)
        for t in texts:
            df += (self._raw(t) > 0)
        self.idf = np.log((1 + len(texts)) / (1 + df)) + 1.0
        return self

    def embed(self, texts: list[str]) -> np.ndarray:
        m = np.stack([self._raw(t) for t in texts])
        if self.idf is not None:
            m = m * self.idf
        n = np.linalg.norm(m, axis=1, keepdims=True)
        return m / np.maximum(n, 1e-9)


class LlamaCppEmbedder:
    def __init__(self, model_path: str, n_threads: int | None = None):
        from llama_cpp import Llama  # optional dependency
        self.name = f"llama.cpp:{model_path.rsplit('/', 1)[-1]}"
        self.llm = Llama(model_path=model_path, embedding=True, n_gpu_layers=0,
                         n_ctx=512, n_threads=n_threads, verbose=False)

    def fit(self, texts):  # no-op, kept for interface parity
        return self

    def embed(self, texts: list[str]) -> np.ndarray:
        out = []
        for t in texts:
            e = self.llm.embed(t)
            v = np.asarray(e[0] if isinstance(e[0], list) else e, dtype=np.float32)
            out.append(v / max(np.linalg.norm(v), 1e-9))
        return np.stack(out)


def make_embedder(model_path: str | None):
    if model_path:
        return LlamaCppEmbedder(model_path)
    return HashedNgramEmbedder()
