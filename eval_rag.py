"""RAG quality evaluation: retrieval + answer correctness + no-answer behaviour.

    uv run python eval_rag.py                                   # extractive baseline, no GPU
    uv run python eval_rag.py --backend llamacpp --model models/qwen2.5-3b-instruct-q4_k_m.gguf
    uv run python eval_rag.py --backend server --server-url http://127.0.0.1:8080

Metrics
    Hit@1 / Hit@3 / MRR  first chunk whose spec key is in gold_keys (and whose
                         SKU matches when the question is SKU-specific)
    answer_accuracy      every keyword group appears in the answer (a group is
                         a list of acceptable spellings)
    no_answer_accuracy   unanswerable questions that end in an abstention
                         (pipeline abstain, or the model says it is not listed)
    false_abstain_rate   answerable questions that were abstained on
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from aorus_rag.cli import make_backend  # noqa: E402
from aorus_rag.pipeline import Pipeline  # noqa: E402
from aorus_rag.textnorm import normalize  # noqa: E402

ABSTAIN_MARKERS = ["未列出", "沒有提供", "沒有列出", "未提供", "not list", "doesn't list", "does not list", "not listed",
                   "no information", "not specified", "not mentioned", "未說明", "沒有相關"]


def gold_rank(retrieved: list[dict], gold_keys: list[str], sku: str | None) -> int | None:
    for i, r in enumerate(retrieved, 1):
        if r["key"] in gold_keys and (sku is None or r["sku"] in (sku, "all") or r["key"] == "SKU差異"):
            return i
    return None


def kw_ok(answer: str, groups: list[list[str]]) -> bool:
    a = normalize(answer).replace(" ", "")
    return all(any(normalize(k).replace(" ", "") in a for k in g) for g in groups)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="extractive", choices=["extractive", "llamacpp", "server"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--server-url", default="http://127.0.0.1:8080")
    ap.add_argument("--embed-model", default=None)
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--n-ctx", type=int, default=4096)
    ap.add_argument("--out", default=str(ROOT / "results"))
    a = ap.parse_args(argv)

    llm = make_backend(a.backend, a.model, a.server_url, a.n_ctx)
    pipe = Pipeline(llm, embed_model=a.embed_model, top_k=a.k, audit_path=None)
    cases = [json.loads(x) for x in (ROOT / "tests/cases/rag_qa.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]

    rows = []
    for c in cases:
        r = pipe.run(c["question"])
        abstained = r.decision == "abstain" or any(m in r.answer.lower() for m in ABSTAIN_MARKERS)
        rank = gold_rank(r.retrieved, c["gold_keys"], c["sku"]) if c["answerable"] else None
        rows.append({"id": c["id"], "q": c["question"], "answerable": c["answerable"], "decision": r.decision,
                     "rank": rank, "abstained": abstained,
                     "answer_ok": (kw_ok(r.answer, c["answer_keywords"]) and not abstained) if c["answerable"] else abstained,
                     "retrieved": [x["key"] + ("/" + x["sku"] if x["sku"] != "all" else "") for x in r.retrieved],
                     "answer": r.answer, "output_events": r.output_events, "timings": r.timings})

    ans = [x for x in rows if x["answerable"]]
    non = [x for x in rows if not x["answerable"]]
    retr = [x for x in ans if x["decision"] != "abstain"]
    timed = [x["timings"] for x in rows if x["timings"].get("gen_tokens")] if a.backend != "extractive" else []
    m = {
        "backend": llm.name, "n_answerable": len(ans), "n_unanswerable": len(non), "top_k": a.k,
        "hit@1": round(sum(1 for x in ans if x["rank"] == 1) / len(ans), 4),
        "hit@3": round(sum(1 for x in ans if x["rank"] and x["rank"] <= 3) / len(ans), 4),
        f"hit@{a.k}": round(sum(1 for x in ans if x["rank"]) / len(ans), 4),
        "mrr": round(sum(1 / x["rank"] for x in ans if x["rank"]) / len(ans), 4),
        "answer_accuracy": round(sum(x["answer_ok"] for x in ans) / len(ans), 4),
        "false_abstain_rate": round(sum(x["abstained"] for x in ans) / len(ans), 4),
        "no_answer_accuracy": round(sum(x["answer_ok"] for x in non) / len(non), 4),
        "retrieval_ms_mean": round(statistics.mean(x["timings"].get("retrieval_ms", 0) for x in retr), 3) if retr else None,
    }
    if timed:
        m.update({"ttft_ms_mean": round(statistics.mean(t["ttft_ms"] for t in timed), 1),
                  "ttft_raw_ms_mean": round(statistics.mean(t["ttft_raw_ms"] for t in timed), 1),
                  "tps_mean": round(statistics.mean(t["tps"] for t in timed), 2)})
    # retrieval ablation (same queries, retriever only)
    abl = {}
    for mode in ("bm25", "dense", "hybrid"):
        pipe.retriever.mode = mode
        rk = []
        for c in [c for c in cases if c["answerable"]]:
            sr = pipe.retriever.search(c["question"], k=a.k, pre_filter=pipe.rfilter.pre_filter, post_filter=pipe.rfilter.post_filter)
            rr = [{"key": h.chunk.meta["key"], "sku": h.chunk.meta["sku"]} for h in sr.hits]
            rk.append(gold_rank(rr, c["gold_keys"], c["sku"]))
        abl[mode] = {"hit@1": round(sum(r == 1 for r in rk) / len(rk), 4),
                     "hit@3": round(sum(bool(r) and r <= 3 for r in rk) / len(rk), 4),
                     "mrr": round(sum(1 / r for r in rk if r) / len(rk), 4)}
    pipe.retriever.mode = "hybrid"
    m["retrieval_ablation"] = abl
    m["embedder"] = pipe.retriever.embedder.name

    fails = [x for x in rows if not x["answer_ok"] or (x["answerable"] and x["rank"] != 1)]

    out = Path(a.out)
    out.mkdir(exist_ok=True)
    tag = a.backend
    (out / f"rag_eval_{tag}.json").write_text(json.dumps({"metrics": m, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    md = [f"### RAG eval — backend `{llm.name}`", "", "| Metric | Value |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in m.items() if k != "retrieval_ablation"]
    md += ["", f"Retrieval ablation (embedder `{m['embedder']}`):", "", "| mode | Hit@1 | Hit@3 | MRR |", "|---|---|---|---|"]
    md += [f"| {k} | {v['hit@1']} | {v['hit@3']} | {v['mrr']} |" for k, v in abl.items()]
    md += ["", f"#### Failure / imperfect-rank cases ({len(fails)})", "", "| id | question | gold rank | answer ok | retrieved (top-k) |", "|---|---|---|---|---|"]
    md += [f"| {x['id']} | {x['q']} | {x['rank']} | {x['answer_ok']} | {', '.join(x['retrieved'])} |" for x in fails]
    (out / f"rag_eval_{tag}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(m, ensure_ascii=False, indent=1))
    for x in fails:
        print(f"  ✗ {x['id']} {x['q']!r} rank={x['rank']} ok={x['answer_ok']} top={x['retrieved'][:3]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
