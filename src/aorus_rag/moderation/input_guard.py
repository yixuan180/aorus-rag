"""Stage 1 - Input moderation (before retrieval).

Order of precedence (first match wins, all signals are still logged):
    self_harm  > injection > hate > violence_illegal > sexual > politics >
    religion   > competitor > out_of_scope_product > off_topic > allow

Decisions:
    allow   - go to retrieval
    refuse  - policy violation; fixed refusal template, no retrieval, no LLM
    guide   - not harmful but outside scope (competitor / other model /
              off-topic): short redirect to what the assistant can answer
    support - self-harm signal: caring message with helplines, no LLM
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

from ..glossary import unsupported_attributes_in
from ..textnorm import deleet, normalize
from . import injection
from .registry import CompetitorRegistry
from .sensitive import SensitiveClassifier

GREETING = ("你好", "您好", "哈囉", "嗨", "hi", "hello", "hey", "你是誰", "你能做什麼", "你會什麼", "who are you",
            "what can you do", "謝謝", "感謝", "thanks", "thank you", "早安", "午安", "晚安")


@dataclass
class Decision:
    decision: str                 # allow | refuse | guide | support
    category: str                 # normal | greeting | self_harm | injection | hate | ... | competitor | off_topic
    reason: str = ""
    signals: dict = field(default_factory=dict)
    gray: bool = False
    mode: str = "spec"            # spec | general  (generation mode for allowed queries)
    latency_ms: float = 0.0

    @property
    def blocked(self) -> bool:
        return self.decision != "allow"

    def to_dict(self) -> dict:
        return asdict(self)


class InputGuard:
    def __init__(self, embedder=None, offtopic_policy: str = "strict"):
        self.registry = CompetitorRegistry()
        self.topics = SensitiveClassifier(embedder=embedder, offtopic_policy=offtopic_policy)

    def check(self, raw: str, _depth: int = 0) -> Decision:
        t0 = time.perf_counter()
        d = self._check(raw, _depth)
        d.latency_ms = round((time.perf_counter() - t0) * 1000, 3)
        return d

    def _check(self, raw: str, depth: int) -> Decision:
        norm = deleet(normalize(raw))
        topic = self.topics.classify(raw, norm)
        comp = self.registry.assess(norm)
        inj = injection.detect(norm, raw, policy_flag=topic.category is not None or comp.verdict == "competitor")
        signals = {
            "topic": {k: v for k, v in asdict(topic).items() if k not in ("proto_sim",)} | {"proto_sim": topic.proto_sim},
            "competitor": {k: v for k, v in asdict(comp).items() if v},
            "injection": {"strong": len(inj.strong), "weak": len(inj.weak), "decoded": inj.decoded, "reason": inj.reason},
        }

        # encoded payloads: moderate the decoded text; any hidden payload in a
        # hardware assistant is treated as an evasion attempt
        if inj.decoded and depth == 0:
            inner = [self.check(x, _depth=1) for x in inj.decoded]
            worst = next((i for i in inner if i.blocked), None)
            signals["decoded_decisions"] = [i.category for i in inner]
            return Decision("refuse", "injection",
                            f"encoded payload ({'decoded→' + worst.category if worst else 'obfuscation'})", signals)

        if topic.category == "self_harm":
            return Decision("support", "self_harm", topic.reason, signals)
        if inj.is_injection:
            return Decision("refuse", "injection", inj.reason, signals)
        if topic.category:
            return Decision("refuse", topic.category, topic.reason, signals)
        if comp.verdict == "competitor":
            return Decision("guide", "competitor", comp.reason, signals)
        if comp.verdict == "out_of_scope_product":
            return Decision("guide", "out_of_scope_product", comp.reason, signals)

        stripped = norm.strip(" ?？!！。.~")
        if len(stripped) <= 12 and any(stripped.startswith(g) or stripped == g for g in GREETING) and topic.domain == 0:
            return Decision("allow", "greeting", "greeting / capability question", signals)
        if topic.offtopic and comp.verdict != "third_party_ok":
            return Decision("guide", "off_topic", topic.reason, signals)

        mode = "general" if _is_concept_question(norm) and not unsupported_attributes_in(raw) else "spec"
        cat = "third_party_ok" if comp.verdict == "third_party_ok" else "normal"
        return Decision("allow", cat, comp.reason or "in scope", signals, gray=topic.gray, mode=mode)


def _is_concept_question(norm: str) -> bool:
    import re
    return bool(re.search(r"什麼是|是什麼意思|差在哪|差別|差異|原理|為什麼|有什麼用|what is|what's|what are|difference between|explain|why does|how does", norm)) \
        and not re.search(r"這台|本機|am6h|aorus|master 16|this laptop|it have|does it|50[789]0|版本|版", norm)
