"""Interactive streaming chat.

    uv run aorus-chat --model models/qwen2.5-3b-instruct-q4_k_m.gguf
    uv run aorus-chat --backend server --server-url http://127.0.0.1:8080
    uv run aorus-chat --backend extractive          # no model, for a quick try
    uv run aorus-chat --model ... --no-moderation   # A/B the guards
    uv run aorus-chat -q "這台有 Thunderbolt 5 嗎"   # one-shot
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .llm import ExtractiveBackend, LlamaCppBackend, LlamaServerBackend

DEFAULT_MODEL = os.environ.get("AORUS_LLM", "models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf")


def make_backend(kind: str, model: str | None = None, server_url: str = "http://127.0.0.1:8080",
                 n_ctx: int = 4096, n_gpu_layers: int = -1, kv_q8: bool = False):
    if kind == "extractive":
        return ExtractiveBackend()
    if kind == "server":
        return LlamaServerBackend(server_url)
    return LlamaCppBackend(model or DEFAULT_MODEL, n_ctx=n_ctx, n_gpu_layers=n_gpu_layers, kv_q8=kv_q8)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AORUS MASTER 16 AM6H local assistant")
    ap.add_argument("--backend", default="llamacpp", choices=["llamacpp", "server", "extractive"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--server-url", default="http://127.0.0.1:8080")
    ap.add_argument("--embed-model", default=os.environ.get("AORUS_EMBED"))
    ap.add_argument("--n-ctx", type=int, default=4096)
    ap.add_argument("--n-gpu-layers", type=int, default=-1)
    ap.add_argument("--kv-q8", action="store_true")
    ap.add_argument("--no-moderation", action="store_true")
    ap.add_argument("--llm-judge", action="store_true", help="send gray-zone queries to the LLM as a second opinion")
    ap.add_argument("--debug", action="store_true", help="print the audit record after each answer")
    ap.add_argument("-q", "--query", default=None)
    a = ap.parse_args(argv)

    from .pipeline import Pipeline
    llm = make_backend(a.backend, a.model, a.server_url, a.n_ctx, a.n_gpu_layers, a.kv_q8)
    pipe = Pipeline(llm, embed_model=a.embed_model, moderation=not a.no_moderation, llm_judge=a.llm_judge)

    def ask(q: str) -> None:
        for piece in pipe.stream(q):
            sys.stdout.write(piece)
            sys.stdout.flush()
        t = pipe.last.timings
        print(f"\n\033[2m[{pipe.last.decision}/{pipe.last.category}] TTFT {t.get('ttft_ms', 0):.0f} ms"
              + (f" | {t['tps']:.1f} tok/s | {t['gen_tokens']} tok" if t.get("gen_tokens") and a.backend != "extractive" else "") + "\033[0m")
        if a.debug:
            print(json.dumps(pipe.last.audit, ensure_ascii=False, indent=1, default=str))

    if a.query:
        ask(a.query)
        return 0
    print("AORUS MASTER 16 AM6H 硬體小幫手（輸入 exit 離開）")
    while True:
        try:
            q = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"exit", "quit"}:
            break
        if q:
            ask(q)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
