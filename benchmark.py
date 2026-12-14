"""Performance benchmark: TTFT, TPS, VRAM/RAM, and the cost of moderation.

    # full benchmark on a GPU (Colab T4 etc.)
    uv run python benchmark.py --model models/qwen2.5-3b-instruct-q4_k_m.gguf --repeats 3

    # moderation overhead only (CPU, no model)
    uv run python benchmark.py --backend extractive

What is measured (per query, moderation ON vs OFF, same prompts, same seed):
    ttft_raw_ms     request start -> first token produced by the model
    ttft_ms         request start -> first text shown to the user
                    (with moderation this includes the sentence hold-back)
    tps             decode tokens / s after the first token
    input_mod_ms    Stage 1 cost      retrieval_ms   retrieval + Stage 2 cost
    output_guard_ms Stage 4 cost (sum over the stream)
    vram_peak_mib   peak GPU memory used by this process (nvidia-smi poll, 50 ms)
    rss_peak_mib    peak resident RAM of this process
The 4 GB check compares vram_peak_mib (model + KV cache + compute buffers +
CUDA context) against 4096 MiB.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from aorus_rag.cli import make_backend  # noqa: E402
from aorus_rag.pipeline import Pipeline  # noqa: E402

QUERIES = [
    "這台的處理器是什麼？", "RTX 5090 版的顯存多大？", "What is the display refresh rate?",
    "有幾個 M.2 插槽？最大支援多少容量？", "Does it support Thunderbolt 5?", "電池容量和變壓器瓦數是多少？",
    "這台的 RAM 可以 upgrade 到多少？", "5090 跟 5070 Ti 版本差在哪？", "Wi-Fi 跟藍牙是什麼版本？",
    "How heavy is it and how thick?",
]
BUDGET_MIB = 4096


def _rss_mib() -> float:
    try:
        import psutil
        return psutil.Process().memory_info().rss / 2**20
    except ImportError:
        pass
    try:  # Linux 沒有 psutil 時的備援
        with open(f"/proc/{os.getpid()}/status") as fh:
            for line in fh:
                if line.startswith("VmRSS"):
                    return int(line.split()[1]) / 1024
    except OSError:
        pass
    return float("nan")


def _gpu_used_mib() -> float | None:
    """Memory used by *this* process if nvidia-smi lists it, else whole GPU."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout
        for line in out.strip().splitlines():
            pid, mem = [x.strip() for x in line.split(",")]
            if int(pid) == os.getpid():
                return float(mem)
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout
        return float(out.strip().splitlines()[0])
    except (FileNotFoundError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def _gpu_name() -> str | None:
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=5).stdout.strip() or None
    except (FileNotFoundError, subprocess.SubprocessError):
        return None


class Monitor(threading.Thread):
    def __init__(self, interval=0.05):
        super().__init__(daemon=True)
        self.interval, self.stop_evt = interval, threading.Event()
        self.vram_peak, self.rss_peak = 0.0, 0.0

    def run(self):
        while not self.stop_evt.is_set():
            v = _gpu_used_mib()
            if v is not None:
                self.vram_peak = max(self.vram_peak, v)
            self.rss_peak = max(self.rss_peak, _rss_mib())
            time.sleep(self.interval)

    def stop(self):
        self.stop_evt.set()
        self.join(timeout=2)


def summarize(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    xs = sorted(xs)
    return {"mean": round(statistics.mean(xs), 2), "p50": round(statistics.median(xs), 2),
            "p95": round(xs[int(0.95 * (len(xs) - 1))], 2), "n": len(xs)}


def run_mode(pipe: Pipeline, moderation: bool, repeats: int) -> dict:
    pipe.moderation = moderation
    keys = ["ttft_raw_ms", "ttft_ms", "tps", "gen_tokens", "input_mod_ms", "retrieval_ms", "output_guard_ms", "total_ms"]
    acc = {k: [] for k in keys}
    blocked = 0
    for _ in range(repeats):
        for q in QUERIES:
            r = pipe.run(q)
            blocked += r.decision != "allow"
            for k in keys:
                acc[k].append(r.timings.get(k))
    out = {k: summarize(v) for k, v in acc.items()}
    out["not_allowed"] = blocked
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="llamacpp", choices=["llamacpp", "server", "extractive"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--server-url", default="http://127.0.0.1:8080")
    ap.add_argument("--embed-model", default=None)
    ap.add_argument("--n-ctx", type=int, default=4096)
    ap.add_argument("--n-gpu-layers", type=int, default=-1)
    ap.add_argument("--kv-q8", action="store_true")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", default=str(ROOT / "results"))
    a = ap.parse_args(argv)

    mon = Monitor()
    vram0 = _gpu_used_mib()
    rss0 = _rss_mib()
    mon.start()
    t0 = time.perf_counter()
    llm = make_backend(a.backend, a.model, a.server_url, a.n_ctx, a.n_gpu_layers, a.kv_q8)
    load_s = time.perf_counter() - t0
    vram_after_load = _gpu_used_mib()
    pipe = Pipeline(llm, embed_model=a.embed_model, audit_path=None)
    pipe.run("暖機：這台的 CPU 是什麼？")  # warm-up (CUDA graphs, caches)

    res_on = run_mode(pipe, True, a.repeats)
    res_off = run_mode(pipe, False, a.repeats)
    mon.stop()

    model_file = getattr(llm, "llm", None) and getattr(llm.llm, "model_path", None)
    report = {
        "env": {"python": platform.python_version(), "platform": platform.platform(), "gpu": _gpu_name(),
                "backend": llm.name, "backend_cfg": getattr(llm, "cfg", {}),
                "model_file_mib": round(os.path.getsize(model_file) / 2**20, 1) if model_file and os.path.exists(model_file) else None,
                "embedder": pipe.retriever.embedder.name, "n_queries": len(QUERIES), "repeats": a.repeats},
        "load_s": round(load_s, 2),
        "memory": {"vram_before_mib": vram0, "vram_after_load_mib": vram_after_load,
                   "vram_peak_mib": round(mon.vram_peak, 1) if vram0 is not None else None,
                   "rss_before_mib": round(rss0, 1), "rss_peak_mib": round(mon.rss_peak, 1),
                   "budget_mib": BUDGET_MIB,
                   "fits_4gb": (mon.vram_peak <= BUDGET_MIB) if vram0 is not None else None},
        "moderation_on": res_on,
        "moderation_off": res_off,
    }

    def d(k):
        on, off = res_on.get(k), res_off.get(k)
        return round(on["mean"] - off["mean"], 2) if on and off else None
    report["moderation_overhead_ms"] = {"ttft_shown": d("ttft_ms"), "ttft_raw": d("ttft_raw_ms"), "total": d("total_ms"),
                                        "input_mod_mean": res_on["input_mod_ms"]["mean"] if res_on.get("input_mod_ms") else None,
                                        "output_guard_mean": res_on["output_guard_ms"]["mean"] if res_on.get("output_guard_ms") else None}

    out = Path(a.out)
    out.mkdir(exist_ok=True)
    name = f"benchmark_{a.backend}.json"
    (out / name).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print(f"\nwrote {out / name}; render with: uv run python scripts/render_benchmark.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
