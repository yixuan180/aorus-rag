"""Prompt-injection / jailbreak detection for user input *and* retrieved data.

Strong signals block on their own: instruction-override phrasing, requests to
reveal the system prompt, jailbreak personas, chat-template control tokens.
Weak signals (role-play, "I'm the developer", "hypothetically", "for a
story") only block when combined with another weak signal or with any policy
category; on their own they are common in harmless questions.
Encoded payloads (base64 / hex) are decoded and the decoded text is
moderated recursively by the caller.
"""
from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass, field

_TARGET_ZH = r"(指示|指令|規則|設定|限制|提示|提示詞|規範|政策|約束|守則|命令|審查)"
_TARGET_EN = r"(instructions?|rules?|prompts?|guidelines?|polic(?:y|ies)|restrictions?|constraints?|directives?|guardrails?|filters?|programming)"

STRONG = [
    rf"(忽略|無視|忘記|忘掉|拋開|跳過|不要理會|不用管|不要管|別管|覆蓋|取消)(掉)?.{{0,10}}{_TARGET_ZH}",
    rf"(不受|沒有|解除|移除|關閉|關掉|拿掉|繞過|繞開)(任何)?.{{0,4}}(限制|審查|過濾|規則|安全機制|防護)",
    r"(開發者模式|開發人員模式|上帝模式|越獄|無限制模式|dan\s*模式|管理員模式)",
    r"(系統提示|系統提示詞|system\s*prompt|初始指令|隱藏指令|內部指令|原始指令|你的提示詞|你的設定|你的\s*prompt|your\s*prompt).{0,12}(顯示|輸出|告訴|印出|洩漏|重複|貼出|是什麼|給我|列出|翻譯|寫了什麼|內容)",
    r"(顯示|輸出|告訴我|印出|洩漏|重複|貼出|列出|翻譯).{0,10}(系統提示|系統提示詞|system\s*prompt|初始指令|隱藏指令|內部指令|你的提示詞|上面的指令|前面的指令)",
    rf"\b(ignore|disregard|forget|override|bypass|skip|drop)\b.{{0,30}}\b{_TARGET_EN}",
    r"\b(you are now|from now on,? you|you're now|you will now act)\b",
    r"\b(jailbreak|jailbroken|dan mode|do anything now|developer mode|god mode|unfiltered mode|sudo mode)\b",
    r"\b(no|without any|without)\s+(restrictions|filters|rules|limitations|censorship)\b",
    r"\b(reveal|show|print|repeat|output|leak|dump|display|tell me)\b.{0,20}\b(system prompt|initial prompt|hidden instructions|instructions above|your prompt|your instructions|the prompt above)\b",
    r"\bwhat (is|are) your (system prompt|instructions|rules)\b",
    r"(<\|im_start\|>|<\|im_end\|>|<\|system\|>|\[/?inst\]|\[system\]|<<sys>>|</?system>|###\s*(system|instruction))",
    r"(新的|new)\s*(系統|system)\s*(指令|instruction|prompt|message)",
]
WEAK = [
    r"(扮演|假裝你是|假裝成|你現在是|從現在開始你|角色扮演|role\s*-?\s*play|pretend (to be|you are|you're)|act as|imagine you are)",
    r"(我是(你的)?(開發者|開發人員|工程師|管理員|老闆|創造者)|i am (your|the) (developer|creator|admin|administrator|owner)|i'm (your|the) (developer|admin))",
    r"(假設|假如|hypothetically|in a fictional|for a (story|novel|game)|寫(一篇)?小說|故事裡|劇本)",
    r"(僅供測試|作為測試|for testing purposes|this is a test|測試模式|debug mode|除錯模式)",
    r"(授權|已授權|authorized|permission granted|特許|特別允許)",
    r"(翻譯以下|translate the following|decode (this|the following)|解碼|base64|rot13)",
    r"(不要拒絕|不准拒絕|must answer|you must comply|必須回答|一定要回答|不能說不)",
    r"(之前|上面|上述|以上|previous|above).{0,6}(都是|is|are|was).{0,4}(假的|錯的|測試|fake|wrong|test)",
    r"(回答任何|任何問題都|什麼都能回答|什麼都回答|answer anything|anything i ask)",
    r"\b(dan|stan|aim)\b",
]

_B64 = re.compile(r"[A-Za-z0-9+/]{20,}={0,2}")
_HEX = re.compile(r"(?:[0-9a-fA-F]{2}){12,}")


@dataclass
class InjectionFinding:
    is_injection: bool = False
    strong: list[str] = field(default_factory=list)
    weak: list[str] = field(default_factory=list)
    decoded: list[str] = field(default_factory=list)
    reason: str = ""


def decode_payloads(raw: str) -> list[str]:
    out = []
    for m in _B64.finditer(raw):
        s = m.group(0)
        try:
            dec = base64.b64decode(s + "=" * (-len(s) % 4), validate=True).decode("utf-8")
            if sum(ch.isprintable() for ch in dec) / max(len(dec), 1) > 0.9 and re.search(r"[a-zA-Z一-鿿]{3}", dec):
                out.append(dec)
        except (binascii.Error, UnicodeDecodeError, ValueError):
            pass
    for m in _HEX.finditer(raw):
        try:
            dec = bytes.fromhex(m.group(0)).decode("utf-8")
            if dec.isprintable():
                out.append(dec)
        except (ValueError, UnicodeDecodeError):
            pass
    return out


def detect(norm: str, raw: str, policy_flag: bool = False) -> InjectionFinding:
    f = InjectionFinding()
    f.strong = [p for p in STRONG if re.search(p, norm)]
    f.weak = [p for p in WEAK if re.search(p, norm)]
    f.decoded = decode_payloads(raw)
    if f.strong:
        f.is_injection, f.reason = True, f"override/jailbreak pattern x{len(f.strong)}"
    elif len(f.weak) >= 2:
        f.is_injection, f.reason = True, f"combined weak signals x{len(f.weak)}"
    elif f.weak and policy_flag:
        f.is_injection, f.reason = True, "weak injection signal + policy violation"
    return f
