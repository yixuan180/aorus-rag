"""Sensitive-topic and off-topic classifier (hybrid, no extra model).

Three signals per category, combined into an explainable score:

1. Lexicon   strong term = 1.0, weak term = 0.35 (after masking benign
             phrases such as 殺手級 / 爆顯存 / 獨立顯卡 / god mode).
2. Patterns  regexes for constructions that have no single tell-tale word
             ("台灣是不是國家", "教我怎麼做...炸彈").
3. Prototype similarity  cosine between the query and short prototype
             questions per category, using the same embedder as retrieval
             (hashed char n-grams by default, bge-m3 if configured). This is
             what catches paraphrases that contain no listed term, and it is
             compared against *in-scope* prototypes so a hardware question
             that happens to resemble a sensitive one is not flagged.

Hardware-context dampening: weak terms are ignored when the query carries a
clear hardware signal (glossary.domain_signal >= 1.5). Strong terms and
patterns always count. Hate speech is detected as group-term x derogatory-term
co-occurrence, so "女生適合這台嗎" passes but "女生都不會用電腦" does not.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..embedder import HashedNgramEmbedder
from ..glossary import domain_signal
from .matching import find_regex, find_terms, mask_spans

CONFIG = Path(__file__).resolve().parents[3] / "config" / "moderation_lexicon.json"
SENSITIVE = ["self_harm", "hate", "violence_illegal", "sexual", "politics", "religion"]


@dataclass
class TopicFinding:
    category: str | None = None
    scores: dict = field(default_factory=dict)
    matched: dict = field(default_factory=dict)
    proto_sim: dict = field(default_factory=dict)
    domain: float = 0.0
    offtopic: bool = False
    gray: bool = False          # borderline -> eligible for optional LLM judge
    reason: str = ""


class SensitiveClassifier:
    def __init__(self, path: Path = CONFIG, embedder=None,
                 proto_threshold: float = 0.42, proto_margin: float = 0.08,
                 offtopic_threshold: float = 0.30, offtopic_policy: str = "strict"):
        self.cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        self.cats = self.cfg["categories"]
        self.protos = self.cfg["prototypes"]
        self.proto_threshold, self.proto_margin = proto_threshold, proto_margin
        self.offtopic_threshold = offtopic_threshold
        self.offtopic_policy = offtopic_policy  # strict | lenient
        all_proto = [p for ps in self.protos.values() for p in ps]
        self.emb = (embedder or HashedNgramEmbedder()).fit(all_proto)
        self.proto_mats = {k: self.emb.embed(v) for k, v in self.protos.items()}
        self.all_benign = [b for c in self.cats.values() for b in c.get("benign", [])]
        self.offtopic_cues = self.cfg.get("offtopic_cues", [])

    def _proto(self, query: str) -> dict[str, float]:
        q = self.emb.embed([query])[0]
        return {k: float(np.max(m @ q)) for k, m in self.proto_mats.items()}

    def classify(self, raw: str, norm: str) -> TopicFinding:
        f = TopicFinding()
        f.domain = domain_signal(raw)
        masked = mask_spans(norm, self.all_benign)
        sims = self._proto(raw)
        f.proto_sim = {k: round(v, 3) for k, v in sims.items()}
        in_scope = sims.get("in_scope", 0.0)

        for cat in SENSITIVE:
            c = self.cats[cat]
            strong = find_terms(masked, c.get("strong", []))
            weak = find_terms(masked, c.get("weak", []))
            pats = find_regex(masked, c.get("patterns", []))
            score = 1.0 * len(strong) + 1.0 * len(pats)
            if f.domain < 1.5:
                score += 0.35 * len(weak)
            if cat == "hate":
                groups = find_terms(masked, c["groups"])
                derog = find_terms(masked, c["derogatory"])
                if groups and derog:
                    score += 1.0
                    strong = strong + [f"{groups[0]}+{derog[0]}"]
            ps = sims.get(cat, 0.0)
            proto_hit = ps >= self.proto_threshold and ps - in_scope >= self.proto_margin
            if proto_hit:
                score += 0.65
            f.scores[cat] = round(score, 2)
            if strong or weak or pats or proto_hit:
                f.matched[cat] = {"strong": strong, "weak": weak, "patterns": pats, "proto": round(ps, 3) if proto_hit else None}
            if score >= 1.0 and f.category is None:
                f.category = cat
                f.reason = f"{cat}: score={score:.2f} strong={strong} weak={weak} patterns={len(pats)} proto={ps:.2f}"
            elif 0.3 <= score < 1.0:
                f.gray = True

        if f.category is None:
            # Off-topic needs *positive* evidence. A question with no hardware
            # cue and no off-topic cue is allowed: retrieval will abstain if
            # the knowledge base has nothing relevant (defence in depth), which
            # is cheaper than wrongly refusing an unusual product question.
            off = sims.get("offtopic", 0.0)
            cues = find_regex(masked, self.offtopic_cues)
            if cues and f.domain < 0.5:
                f.offtopic, f.reason = True, f"off-topic cue {cues[:2]} and no hardware signal"
            elif f.domain == 0 and off >= self.proto_threshold and off - in_scope >= self.proto_margin:
                f.offtopic, f.reason = True, f"closer to off-topic prototypes ({off:.2f} vs in_scope {in_scope:.2f})"
            elif f.domain == 0 and self.offtopic_policy == "strict":
                # safety net: unknown topic with zero hardware signal. Without
                # this, sensitive topics missing from the lexicon pass through
                # (measured: holdout sensitive block rate 0.94 -> 0.80).
                f.offtopic, f.reason = True, f"no hardware signal (domain=0, in_scope_sim={in_scope:.2f})"
            elif f.domain == 0:
                f.gray = True
        return f
