"""Download the GGUF models used by the default configuration into models/.

    uv run python scripts/download_models.py            # LLM + embedding
    uv run python scripts/download_models.py --llm-only
"""
import argparse
from pathlib import Path

from huggingface_hub import hf_hub_download

MODELS = {
    # 1.93 GB, Q4_K_M: the default generator (fits 4 GB VRAM with KV cache + CUDA context)
    "llm": ("lmstudio-community/Qwen3-4B-Instruct-2507-GGUF", "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"),
    # 635 MB, Q8_0, runs on CPU (n_gpu_layers=0) -> 0 VRAM
    "embed": ("KimChen/bge-m3-GGUF", "bge-m3-q8_0.gguf"),
}
# Alternatives worth benchmarking (see README "Model choice"):
#   bartowski/Qwen2.5-1.5B-Instruct-GGUF  Qwen2.5-1.5B-Instruct-Q4_K_M.gguf   (~1.0 GB, faster, weaker zh)
#   bartowski/Qwen2.5-3B-Instruct-GGUF    Qwen2.5-3B-Instruct-Q5_K_M.gguf     (~2.2 GB, slightly better quality)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm-only", action="store_true")
    ap.add_argument("--dir", default="models")
    a = ap.parse_args()
    Path(a.dir).mkdir(exist_ok=True)
    for name, (repo, fn) in MODELS.items():
        if a.llm_only and name != "llm":
            continue
        p = hf_hub_download(repo_id=repo, filename=fn, local_dir=a.dir)
        print(f"{name}: {p}")
