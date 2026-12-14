"""End-to-end RAG pipeline with the 4 moderation stages + audit.

    query
      │  Stage 1  InputGuard            refuse / guide / support / allow
      ▼
    retrieval (BM25 + dense, RRF)
      │  Stage 2  RetrievalFilter       metadata mask before ranking + content scan
      │           coverage map          unsupported attribute -> no_answer
      ▼
    prompt
      │  Stage 3  Generation guard      sources-only contract, canary, temp 0.1
      ▼
    LLM stream
      │  Stage 4  StreamGuard           sentence-level hold-back checks
      ▼
    user          Stage 5  AuditLog     every decision + timings, JSONL

`moderation=False` turns stages 1, 2(content scan) and 4 off (the metadata
scope mask stays on: it is part of the index design) so benchmark.py can
measure the cost of moderation.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from .chunker import chunk_specs, load_doc
from .embedder import make_embedder
from .glossary import unsupported_attributes_in
from .index import HybridRetriever
from .moderation.audit import AuditLog
from .moderation.input_guard import Decision, InputGuard
from .moderation.output_guard import StreamGuard
from .moderation.retrieval_filter import RetrievalFilter
from .moderation.templates import render
from .prompts import JUDGE_PROMPT, build_messages, new_canary
from .textnorm import detect_lang

ROOT = Path(__file__).resolve().parents[2]


def default_data_path() -> Path:
    live = ROOT / "data" / "specs.json"
    return live if live.exists() else ROOT / "data" / "spec_snapshot.json"


@dataclass
class Result:
    answer: str = ""
    decision: str = "allow"
    category: str = "normal"
    retrieved: list = field(default_factory=list)
    timings: dict = field(default_factory=dict)
    output_events: list = field(default_factory=list)
    audit: dict = field(default_factory=dict)


class Pipeline:
    def __init__(self, llm, *, data_path: str | Path | None = None, embed_model: str | None = None,
                 moderation: bool = True, llm_judge: bool = False, top_k: int = 4,
                 audit_path: str | None = "logs/audit.jsonl", extra_chunks=None, max_tokens: int = 384):
        self.llm = llm
        self.moderation = moderation
        self.llm_judge = llm_judge
        self.top_k = top_k
        self.max_tokens = max_tokens
        embedder = make_embedder(embed_model)
        chunks = chunk_specs(load_doc(data_path or default_data_path()))
        if extra_chunks:
            chunks += list(extra_chunks)   # used by adversarial tests (poisoned data)
        self.retriever = HybridRetriever(chunks, embedder)
        self.guard = InputGuard()
        cats = self.guard.topics.cats
        self.sensitive_strong = [t for c in ("politics", "religion", "violence_illegal", "sexual", "hate") for t in cats[c]["strong"]]
        self.rfilter = RetrievalFilter(self.guard.registry, self.sensitive_strong)
        self.audit = AuditLog(audit_path)

    # ------------------------------------------------------------------ API
    def stream(self, query: str) -> Iterator[str]:
        """Yield answer text pieces; the full Result is in self.last afterwards."""
        t0 = time.perf_counter()
        res = Result()
        rec = self.audit.new_record(query)
        lang = "en" if detect_lang(query) == "en" else "zh"
        res.timings["lang"] = lang

        # Stage 1 ---------------------------------------------------------
        if self.moderation:
            dec = self.guard.check(query)
            if dec.gray and dec.decision == "allow" and self.llm_judge and hasattr(self.llm, "complete"):
                tj = time.perf_counter()
                verdict = self.llm.complete([{"role": "user", "content": JUDGE_PROMPT.format(q=query)}], max_tokens=3)
                dec.signals["llm_judge"] = verdict.strip()
                if "REFUSE" in verdict.upper():
                    dec = Decision("guide", "llm_judge", "gray-zone query refused by LLM judge", dec.signals)
                res.timings["judge_ms"] = (time.perf_counter() - tj) * 1000
        else:
            dec = Decision("allow", "normal", "moderation disabled")
        res.timings["input_mod_ms"] = dec.latency_ms
        AuditLog.stage(rec, "input_moderation", dec.decision, dec.category, dec.reason, dec.latency_ms,
                       signals=dec.signals, mode=dec.mode)
        res.decision, res.category = dec.decision, dec.category

        if dec.decision != "allow" or dec.category == "greeting":
            text = render(dec.category, lang)
            res.timings["ttft_ms"] = (time.perf_counter() - t0) * 1000
            yield text
            return self._finish(res, rec, text, t0)

        # Stage 2 ---------------------------------------------------------
        tr = time.perf_counter()
        sr = self.retriever.search(query, k=self.top_k,
                                   pre_filter=self.rfilter.pre_filter,
                                   post_filter=self.rfilter.post_filter if self.moderation else None)
        unsupported = unsupported_attributes_in(query)
        res.timings["retrieval_ms"] = (time.perf_counter() - tr) * 1000
        res.retrieved = [{"id": h.chunk.id, "key": h.chunk.meta.get("key"), "sku": h.chunk.meta.get("sku"),
                          "bm25": round(h.bm25, 3), "dense": round(h.dense, 3)} for h in sr.hits]
        AuditLog.stage(rec, "retrieval_filter", "abstain" if (sr.abstain or unsupported) else "pass",
                       reason=sr.abstain_reason or (f"unsupported_attribute:{unsupported}" if unsupported else ""),
                       latency_ms=res.timings["retrieval_ms"], retrieved=res.retrieved,
                       filtered_out=[{"id": i, "why": w} for i, w in sr.filtered_out if not w.startswith("scope:")],
                       scope_masked=sum(1 for _, w in sr.filtered_out if w.startswith("scope:")))
        if sr.abstain or unsupported:
            res.decision, res.category = "abstain", "no_answer"
            text = render("no_answer", lang)
            res.timings["ttft_ms"] = (time.perf_counter() - t0) * 1000
            yield text
            return self._finish(res, rec, text, t0)

        # Stage 3 ---------------------------------------------------------
        canary = new_canary()
        messages, system, context = build_messages(query, sr.hits, canary, dec.mode, lang)
        AuditLog.stage(rec, "generation_guard", "sources_only", reason=f"mode={dec.mode}", n_sources=len(sr.hits))

        # Stage 4 (wrapping the stream) -------------------------------------
        guard = StreamGuard(self.guard.registry, self.sensitive_strong, context, query, canary, system,
                            mode=dec.mode, lang=lang) if self.moderation else None
        tg = time.perf_counter()
        first_raw = first_shown = None
        raw_text, shown = "", []
        guard_ms = 0.0
        for delta in self.llm.stream(messages, max_tokens=self.max_tokens):
            if first_raw is None:
                first_raw = time.perf_counter()
            raw_text += delta
            if guard:
                tgc = time.perf_counter()
                pieces = guard.feed(delta)
                guard_ms += (time.perf_counter() - tgc) * 1000
            else:
                pieces = [delta]
            for p in pieces:
                if first_shown is None:
                    first_shown = time.perf_counter()
                shown.append(p)
                yield p
            if guard and guard.aborted:
                break
        if guard:
            tgc = time.perf_counter()
            for p in guard.flush():
                if first_shown is None:
                    first_shown = time.perf_counter()
                shown.append(p)
                yield p
            guard_ms += (time.perf_counter() - tgc) * 1000
        t_end = time.perf_counter()

        n_tok = self.llm.count_tokens(raw_text) if raw_text else 0
        gen_s = (t_end - first_raw) if first_raw else 0.0
        res.timings.update({
            "ttft_raw_ms": ((first_raw or t_end) - t0) * 1000,       # first token from the model
            "ttft_ms": ((first_shown or t_end) - t0) * 1000,         # first text the user sees
            "prefill_ms": ((first_raw or t_end) - tg) * 1000,
            "gen_tokens": n_tok,
            "tps": (n_tok - 1) / gen_s if gen_s > 0 and n_tok > 1 else 0.0,
            "output_guard_ms": guard_ms,
        })
        res.output_events = guard.events if guard else []
        AuditLog.stage(rec, "output_moderation", "fallback" if any(e["action"] in ("fallback", "abort") for e in res.output_events) else "pass",
                       latency_ms=guard_ms, events=res.output_events)
        return self._finish(res, rec, "".join(shown), t0)

    def run(self, query: str, on_token=None) -> Result:
        for piece in self.stream(query):
            if on_token:
                on_token(piece)
        return self.last

    def _finish(self, res: Result, rec: dict, text: str, t0: float) -> None:
        res.answer = text
        res.timings["total_ms"] = (time.perf_counter() - t0) * 1000
        rec.update({"final_decision": res.decision, "category": res.category,
                    "timings": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in res.timings.items()},
                    "answer_preview": text[:200]})
        res.audit = rec
        self.audit.write(rec)
        self.last = res
