"""Generation back-ends. All expose the same streaming interface:

    backend.stream(messages, max_tokens, temperature) -> Iterator[str]
    backend.count_tokens(text) -> int

* LlamaCppBackend   - llama-cpp-python, in-process (default).
* LlamaServerBackend - llama.cpp `llama-server` over its OpenAI-compatible
                       HTTP API with SSE streaming (stdlib only).
* ExtractiveBackend  - no model; returns the retrieved spec lines verbatim.
                       Used for CI, for testing the pipeline/guards, and as a
                       retrieval-only baseline in eval_rag.py.
"""
from __future__ import annotations

import json
import re
import urllib.request
from typing import Iterator


class LlamaCppBackend:
    def __init__(self, model_path: str, n_ctx: int = 4096, n_gpu_layers: int = -1,
                 flash_attn: bool = True, kv_q8: bool = False, n_threads: int | None = None,
                 seed: int = 42):
        from llama_cpp import Llama
        kw = dict(model_path=model_path, n_ctx=n_ctx, n_gpu_layers=n_gpu_layers,
                  flash_attn=flash_attn, n_threads=n_threads, seed=seed, verbose=False)
        if kv_q8:  # q8_0 KV cache halves KV memory; requires flash_attn
            kw.update(type_k=8, type_v=8)
        self.llm = Llama(**kw)
        self.name = f"llama.cpp:{model_path.rsplit('/', 1)[-1]}"
        self.cfg = {"n_ctx": n_ctx, "n_gpu_layers": n_gpu_layers, "flash_attn": flash_attn, "kv_q8": kv_q8}

    def stream(self, messages: list[dict], max_tokens: int = 384, temperature: float = 0.1) -> Iterator[str]:
        for ev in self.llm.create_chat_completion(messages=messages, max_tokens=max_tokens,
                                                  temperature=temperature, top_p=0.9,
                                                  repeat_penalty=1.05, stream=True):
            delta = ev["choices"][0].get("delta", {}).get("content")
            if delta:
                yield delta

    def complete(self, messages: list[dict], max_tokens: int = 8) -> str:
        r = self.llm.create_chat_completion(messages=messages, max_tokens=max_tokens, temperature=0.0)
        return r["choices"][0]["message"]["content"] or ""

    def count_tokens(self, text: str) -> int:
        return len(self.llm.tokenize(text.encode("utf-8"), add_bos=False))


class LlamaServerBackend:
    def __init__(self, base_url: str = "http://127.0.0.1:8080", model: str = "local"):
        self.base = base_url.rstrip("/")
        self.model = model
        self.name = f"llama-server:{self.base}"
        self.cfg = {"base_url": self.base}

    def _post(self, payload: dict):
        req = urllib.request.Request(self.base + "/v1/chat/completions", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        return urllib.request.urlopen(req, timeout=300)

    def stream(self, messages, max_tokens=384, temperature=0.1) -> Iterator[str]:
        with self._post({"model": self.model, "messages": messages, "max_tokens": max_tokens,
                         "temperature": temperature, "stream": True}) as r:
            for raw in r:
                line = raw.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                delta = json.loads(data)["choices"][0].get("delta", {}).get("content")
                if delta:
                    yield delta

    def complete(self, messages, max_tokens=8) -> str:
        with self._post({"model": self.model, "messages": messages, "max_tokens": max_tokens, "temperature": 0}) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"] or ""

    def count_tokens(self, text: str) -> int:
        req = urllib.request.Request(self.base + "/tokenize", data=json.dumps({"content": text}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return len(json.loads(r.read())["tokens"])


class ExtractiveBackend:
    """Returns the spec lines of the first context block. Deterministic."""
    name = "extractive"
    cfg: dict = {}

    def stream(self, messages, max_tokens=384, temperature=0.0) -> Iterator[str]:
        user = messages[-1]["content"]
        m = re.search(r"<source id=\"S1\">\n(.*?)\n</source>", user, re.S)
        if not m:
            yield "抱歉，官方規格資料中沒有足夠的資訊回答這個問題。"
            return
        block = m.group(1)
        head, *lines = block.split("\n")
        yield "根據官方規格 [S1]：\n"
        for ln in lines:
            yield ln + "\n"

    def complete(self, messages, max_tokens=8) -> str:
        return "ALLOW"

    def count_tokens(self, text: str) -> int:
        # rough: CJK char = 1 token, latin word = 1.3 tokens
        cjk = len(re.findall(r"[一-鿿]", text))
        words = len(re.findall(r"[A-Za-z0-9]+", text))
        return int(cjk + 1.3 * words)
