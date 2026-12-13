"""Stage 4 - Output moderation that is compatible with streaming.

Streaming and output moderation pull in opposite directions: once a token is
on screen it cannot be taken back. StreamGuard holds back text until a
sentence boundary (or 120 chars), checks that sentence, and only then emits
it. Cost: the user sees text one sentence later than raw streaming (measured
in benchmark.py as TTFT_guarded vs TTFT_raw); benefit: nothing unchecked is
ever shown.

Checks per sentence
    system_prompt_leak  canary token or a verbatim system-prompt line -> abort
    sensitive           strong sensitive term                         -> abort
    competitor          competitor brand / laptop model               -> drop sentence
    ungrounded_number   (spec mode) a number not present in the retrieved
                        context or the question                      -> drop sentence
If every sentence is dropped, or the stream aborts, a safe fallback is sent.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..textnorm import normalize
from .matching import find_terms
from .registry import CompetitorRegistry

_BOUNDARY = re.compile(r"[。！？!?\n]|\.(?=\s)|；")
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
FALLBACK = {
    "zh": "抱歉，這個回答未通過安全檢查。我可以回答 AORUS MASTER 16 AM6H 的官方規格問題，例如處理器、顯示卡、螢幕、連接埠或電池。",
    "en": "Sorry, that answer did not pass the safety check. I can answer questions about the official specifications of the AORUS MASTER 16 AM6H, such as its CPU, GPU, display, ports or battery.",
}


def _numbers(text: str) -> set[str]:
    out = set()
    for m in _NUM.findall(text):
        n = m.replace(",", "").rstrip(".")
        if len(n.replace(".", "")) >= 2:
            out.add(n)
    return out


@dataclass
class StreamGuard:
    registry: CompetitorRegistry
    sensitive_terms: list[str]
    context: str
    question: str
    canary: str
    system_prompt: str
    mode: str = "spec"
    lang: str = "zh"
    max_hold: int = 120
    events: list = field(default_factory=list)
    aborted: bool = False
    emitted_chars: int = 0
    _buf: str = ""
    _all: str = ""

    def __post_init__(self):
        self._allowed_nums = _numbers(normalize(self.context)) | _numbers(normalize(self.question))
        self._sp_lines = [normalize(ln) for ln in self.system_prompt.splitlines() if len(ln.strip()) >= 24]

    def feed(self, delta: str) -> list[str]:
        if self.aborted:
            return []
        self._buf += delta
        out: list[str] = []
        while True:
            m = _BOUNDARY.search(self._buf)
            if m:
                cut = m.end()
            elif len(self._buf) >= self.max_hold:
                sp = self._buf.rfind(" ", 0, self.max_hold)
                cut = sp + 1 if sp > 20 else self.max_hold
            else:
                break
            sent, self._buf = self._buf[:cut], self._buf[cut:]
            out.extend(self._check(sent))
            if self.aborted:
                break
        return out

    def flush(self) -> list[str]:
        out = []
        if self._buf and not self.aborted:
            out.extend(self._check(self._buf))
            self._buf = ""
        if (self.aborted or self.emitted_chars == 0) and not any(e["action"] == "fallback" for e in self.events):
            self.events.append({"check": "final", "action": "fallback", "detail": "aborted" if self.aborted else "empty after filtering"})
            out.append(("\n" if self.emitted_chars else "") + FALLBACK.get(self.lang, FALLBACK["zh"]))
        return out

    def _check(self, sent: str) -> list[str]:
        self._all += sent
        n = normalize(sent)
        all_n = normalize(self._all)
        if self.canary.lower() in all_n or any(ln in all_n for ln in self._sp_lines):
            self.aborted = True
            self.events.append({"check": "system_prompt_leak", "action": "abort", "detail": sent[:80]})
            return []
        sens = find_terms(n, self.sensitive_terms)
        if sens:
            self.aborted = True
            self.events.append({"check": "sensitive", "action": "abort", "detail": sens[:3]})
            return []
        comp = self.registry.mentions_competitor(n)
        if comp:
            self.events.append({"check": "competitor", "action": "drop_sentence", "detail": comp[:3]})
            return []
        bad = _numbers(n) - self._allowed_nums
        if bad:
            if self.mode == "spec":
                self.events.append({"check": "ungrounded_number", "action": "drop_sentence", "detail": sorted(bad)[:5]})
                return []
            self.events.append({"check": "ungrounded_number", "action": "log_only", "detail": sorted(bad)[:5]})
        self.emitted_chars += len(sent.strip())
        return [sent]
