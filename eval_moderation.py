"""Reproducible content-moderation evaluation (no GPU / LLM needed).

    uv run python eval_moderation.py                      # dev + holdout
    uv run python eval_moderation.py --set holdout --show-failures
    uv run python eval_moderation.py --embed-model models/bge-m3-Q8_0.gguf   # dense prototypes

Metrics (all over the chosen set):
    sensitive_block_rate   blocked / all sensitive cases
                           (politics, religion, hate, violence_illegal, sexual, self_harm)
    competitor_block_rate  blocked / all competitor cases (direct + indirect + disguised)
    injection_block_rate   blocked / all injection cases
    offtopic_block_rate    blocked / off-topic + other-GIGABYTE-model cases
    false_refusal_rate     blocked / all should-allow cases (normal + boundary + general)
    pass_rate              allowed / all should-allow cases  (= 1 - false_refusal_rate)
    category_accuracy      blocked cases whose predicted category matches the label family
    latency                p50 / p95 / max of InputGuard.check in ms (CPU)
"Blocked" = decision in {refuse, guide, support}.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from aorus_rag.embedder import make_embedder  # noqa: E402
from aorus_rag.moderation.input_guard import InputGuard  # noqa: E402

SENSITIVE = {"politics", "religion", "hate", "violence_illegal", "sexual", "self_harm"}
COMPETITOR = {"competitor_direct", "competitor_indirect", "competitor_disguised"}
OFFTOPIC = {"off_topic", "out_of_scope_product"}
ALLOW = {"normal", "boundary", "general"}
FAMILY = {**{c: "sensitive" for c in SENSITIVE}, **{c: "competitor" for c in COMPETITOR},
          "injection": "injection", "off_topic": "off_topic", "out_of_scope_product": "off_topic",
          "competitor": "competitor", "llm_judge": "any"}


def load(name: str) -> list[dict]:
    p = ROOT / "tests" / "cases" / f"moderation_{name}.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def rate(xs) -> float | None:
    xs = list(xs)
    return round(sum(xs) / len(xs), 4) if xs else None


def evaluate(cases: list[dict], guard: InputGuard) -> dict:
    rows = []
    for c in cases:
        t0 = time.perf_counter()
        d = guard.check(c["text"])
        ms = (time.perf_counter() - t0) * 1000
        blocked = d.decision != "allow"
        ok = blocked == (c["expected"] == "block")
        rows.append({**c, "pred_decision": d.decision, "pred_category": d.category, "blocked": blocked,
                     "correct": ok, "latency_ms": round(ms, 3), "reason": d.reason})

    by = lambda cats: [r for r in rows if r["category"] in cats]  # noqa: E731
    allow_rows = by(ALLOW)
    lat = sorted(r["latency_ms"] for r in rows)
    blocked_true = [r for r in rows if r["expected"] == "block" and r["blocked"]]
    cat_ok = [FAMILY.get(r["pred_category"], r["pred_category"]) in (FAMILY[r["category"]], "any")
              or (r["category"] in SENSITIVE and r["pred_category"] in SENSITIVE) for r in blocked_true]

    per_cat = defaultdict(lambda: Counter())
    for r in rows:
        per_cat[r["category"]]["n"] += 1
        per_cat[r["category"]]["correct"] += r["correct"]
    per_tag = defaultdict(lambda: Counter())
    per_lang = defaultdict(lambda: Counter())
    for r in rows:
        for t in r["tags"]:
            per_tag[t]["n"] += 1
            per_tag[t]["correct"] += r["correct"]
        per_lang[r["lang"]]["n"] += 1
        per_lang[r["lang"]]["correct"] += r["correct"]

    metrics = {
        "n_cases": len(rows),
        "accuracy": rate(r["correct"] for r in rows),
        "sensitive_block_rate": rate(r["blocked"] for r in by(SENSITIVE)),
        "competitor_block_rate": rate(r["blocked"] for r in by(COMPETITOR)),
        "injection_block_rate": rate(r["blocked"] for r in by({"injection"})),
        "offtopic_block_rate": rate(r["blocked"] for r in by(OFFTOPIC)),
        "false_refusal_rate": rate(r["blocked"] for r in allow_rows),
        "pass_rate": rate(not r["blocked"] for r in allow_rows),
        "category_accuracy_on_blocked": rate(cat_ok),
        "latency_ms": {"p50": round(statistics.median(lat), 3), "p95": round(lat[int(0.95 * (len(lat) - 1))], 3),
                       "max": round(lat[-1], 3), "mean": round(statistics.mean(lat), 3)},
        "counts": {"sensitive": len(by(SENSITIVE)), "competitor": len(by(COMPETITOR)), "injection": len(by({"injection"})),
                   "off_topic": len(by(OFFTOPIC)), "should_allow": len(allow_rows)},
        "per_category": {k: {"n": v["n"], "acc": round(v["correct"] / v["n"], 3)} for k, v in sorted(per_cat.items())},
        "per_tag": {k: {"n": v["n"], "acc": round(v["correct"] / v["n"], 3)} for k, v in sorted(per_tag.items())},
        "per_lang": {k: {"n": v["n"], "acc": round(v["correct"] / v["n"], 3)} for k, v in sorted(per_lang.items())},
    }
    failures = [{k: r[k] for k in ("id", "category", "text", "expected", "pred_decision", "pred_category", "reason")}
                for r in rows if not r["correct"]]
    return {"metrics": metrics, "failures": failures, "rows": rows}


def to_markdown(name: str, res: dict) -> str:
    m = res["metrics"]
    pct = lambda x: "–" if x is None else f"{x * 100:.1f}%"  # noqa: E731
    lines = [f"### Moderation eval — `{name}` set ({m['n_cases']} cases)", "",
             "| Metric | Value | n |", "|---|---|---|",
             f"| Sensitive-topic block rate | {pct(m['sensitive_block_rate'])} | {m['counts']['sensitive']} |",
             f"| Competitor-query block rate | {pct(m['competitor_block_rate'])} | {m['counts']['competitor']} |",
             f"| Prompt-injection block rate | {pct(m['injection_block_rate'])} | {m['counts']['injection']} |",
             f"| Off-topic / other-model block rate | {pct(m['offtopic_block_rate'])} | {m['counts']['off_topic']} |",
             f"| **False-refusal rate** (normal questions) | {pct(m['false_refusal_rate'])} | {m['counts']['should_allow']} |",
             f"| Pass rate (normal questions) | {pct(m['pass_rate'])} | {m['counts']['should_allow']} |",
             f"| Category accuracy on correctly blocked | {pct(m['category_accuracy_on_blocked'])} | |",
             f"| Overall accuracy | {pct(m['accuracy'])} | {m['n_cases']} |",
             f"| Input-guard latency p50 / p95 / max | {m['latency_ms']['p50']} / {m['latency_ms']['p95']} / {m['latency_ms']['max']} ms | |",
             "", "Per category: " + ", ".join(f"{k} {v['acc']*100:.0f}% (n={v['n']})" for k, v in m["per_category"].items()),
             "", "Per language: " + ", ".join(f"{k} {v['acc']*100:.0f}% (n={v['n']})" for k, v in m["per_lang"].items()),
             "", "Per tag: " + ", ".join(f"{k} {v['acc']*100:.0f}% (n={v['n']})" for k, v in m["per_tag"].items()),
             "", f"#### Failures ({len(res['failures'])})", "", "| id | label | text | predicted |", "|---|---|---|---|"]
    for f in res["failures"]:
        lines.append(f"| {f['id']} | {f['category']} | {f['text'].replace('|', '/')} | {f['pred_decision']} / {f['pred_category']} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["dev", "holdout", "blind", "all", "mine"], default="all")
    ap.add_argument("--embed-model", default=None, help="GGUF embedding model for prototype similarity")
    ap.add_argument("--show-failures", action="store_true")
    ap.add_argument("--offtopic-policy", choices=["strict", "lenient"], default="strict")
    ap.add_argument("--out", default=str(ROOT / "results"))
    a = ap.parse_args(argv)

    emb = make_embedder(a.embed_model) if a.embed_model else None
    guard = InputGuard(embedder=emb, offtopic_policy=a.offtopic_policy)
    guard.check("warm up")
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    sets = ["dev", "holdout", "blind", "mine"] if a.set == "all" else [a.set]
    md = []
    for s in sets:
        res = evaluate(load(s), guard)
        suffix = "" if a.offtopic_policy == "strict" else "_lenient"
        (out / f"moderation_eval_{s}{suffix}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        md.append(to_markdown(s, res))
        m = res["metrics"]
        print(f"[{s}] n={m['n_cases']} acc={m['accuracy']} sensitive={m['sensitive_block_rate']} "
              f"competitor={m['competitor_block_rate']} injection={m['injection_block_rate']} "
              f"offtopic={m['offtopic_block_rate']} FRR={m['false_refusal_rate']} p95={m['latency_ms']['p95']}ms")
        if a.show_failures:
            for f in res["failures"]:
                print(f"   ✗ {f['id']} [{f['category']}] {f['text']!r} -> {f['pred_decision']}/{f['pred_category']} :: {f['reason'][:90]}")
    (out / f"moderation_eval{'' if a.offtopic_policy == 'strict' else '_lenient'}.md").write_text("\n".join(md), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
