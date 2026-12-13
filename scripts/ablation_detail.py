import json
import sys

sys.path.insert(0, "src")
sys.path.insert(0, ".")
from aorus_rag.llm import ExtractiveBackend
from aorus_rag.pipeline import Pipeline
from eval_rag import gold_rank

p = Pipeline(ExtractiveBackend(), audit_path=None)
cases = [json.loads(x) for x in open("tests/cases/rag_qa.jsonl", encoding="utf-8") if x.strip()]

print("只列出三種方法排名不同的題目（數字 = 正確段落排第幾名）\n")
for c in cases:
    if not c["answerable"]:
        continue
    ranks = {}
    for mode in ("bm25", "dense", "hybrid"):
        p.retriever.mode = mode
        sr = p.retriever.search(c["question"], k=4,
                                pre_filter=p.rfilter.pre_filter, post_filter=p.rfilter.post_filter)
        hits = [{"key": h.chunk.meta["key"], "sku": h.chunk.meta["sku"]} for h in sr.hits]
        ranks[mode] = gold_rank(hits, c["gold_keys"], c["sku"])
    if len(set(ranks.values())) > 1:
        print(c["id"], c["question"], ranks)