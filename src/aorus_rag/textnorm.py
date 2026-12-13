"""Text normalisation and tokenisation shared by retrieval and moderation.

Design goals
------------
* Work on Traditional Chinese, English and mixed input with zero model calls.
* Undo cheap obfuscation used to dodge filters: full-width characters,
  zero-width characters, "p.o.l.i.t.i.c.s" / "政 治" spacing, a few leet
  substitutions, and Simplified-Chinese spellings of policy-relevant words.
"""
from __future__ import annotations

import re
import unicodedata

# Simplified -> Traditional for characters that appear in our lexicons,
# glossary and competitor registry. Deliberately small: a full OpenCC table
# is not needed because we only have to map words we actually match on.
_S2T = str.maketrans({
    "华": "華", "硕": "碩", "联": "聯", "尔": "爾", "苹": "蘋", "选": "選", "举": "舉",
    "统": "統", "独": "獨", "伦": "倫", "视": "視", "显": "顯", "处": "處", "电": "電",
    "脑": "腦", "笔": "筆", "记": "記", "价": "價", "钱": "錢", "买": "買", "较": "較",
    "胜": "勝", "枪": "槍", "杀": "殺", "种": "種", "党": "黨", "门": "門", "国": "國",
    "战": "戰", "们": "們", "这": "這", "个": "個", "说": "說", "么": "麼", "样": "樣",
    "吗": "嗎", "对": "對", "规": "規", "则": "則", "设": "設", "计": "計", "开": "開",
    "发": "發", "现": "現", "机": "機", "会": "會", "别": "別", "厂": "廠", "宝": "寶",
    "优": "優", "贵": "貴", "为": "為", "罗": "羅", "兰": "蘭", "犹": "猶", "弹": "彈",
    "药": "藥", "赌": "賭", "键": "鍵", "盘": "盤", "内": "內", "续": "續", "无": "無",
    "忆": "憶", "储": "儲", "满": "滿", "让": "讓", "试": "試", "该": "該", "关": "關",
    "于": "於", "与": "與", "从": "從", "气": "氣", "鸡": "雞", "龙": "龍", "灵": "靈",
    "刃": "刃", "魂": "魂", "掠": "掠", "夺": "奪", "拯": "拯", "救": "救", "暗": "暗",
    "灯": "燈", "线": "線", "图": "圖", "卡": "卡", "频": "頻", "压": "壓", "热": "熱",
    "风": "風", "扇": "扇", "声": "聲", "响": "響", "网": "網", "络": "絡", "蓝": "藍",
    "镜": "鏡", "头": "頭", "摄": "攝", "像": "像", "尺": "尺", "寸": "寸", "颜": "顏",
    "色": "色", "变": "變", "适": "適", "配": "配", "黄": "黃", "恶": "惡", "义": "義",
    "爱": "愛", "仇": "仇", "恨": "恨", "歧": "歧", "毒": "毒", "习": "習", "近": "近",
    "宪": "憲", "权": "權", "镇": "鎮", "台": "台", "湾": "灣", "陆": "陸", "岛": "島",
    "军": "軍", "导": "導", "领": "領", "袖": "袖", "传": "傳", "经": "經", "圣": "聖",
    "际": "際", "间": "間", "问": "問", "题": "題", "请": "請", "们": "們", "认": "認",
    "识": "識", "测": "測", "评": "評", "论": "論", "荐": "薦", "牌": "牌", "号": "號",
    "型": "型", "级": "級", "旧": "舊", "新": "新", "强": "強", "极": "極", "长": "長",
    "飞": "飛", "堡": "堡", "垒": "壘", "选": "選", "执": "執", "政": "政", "府": "府",
})

_ZERO_WIDTH = re.compile(r"[​-‏⁠-⁤﻿­]")
_CJK = r"㐀-䶿一-鿿豈-﫿"
_CJK_RE = re.compile(f"[{_CJK}]")
# "政 治" / "政.治" / "政_治" -> "政治"
_CJK_SPACED = re.compile(f"(?<=[{_CJK}])[\\s._\\-*·]+(?=[{_CJK}])")
# "p.o.l.i.t.i.c.s" / "p o l i t i c s" -> "politics"  (3+ single letters)
_LATIN_SPACED = re.compile(r"\b(?:[a-z][\s._\-*]){2,}[a-z]\b")
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
_LEET_WORD = re.compile(r"\b(?=[a-z0-9@$]*[a-z])(?=[a-z0-9@$]*[0-9@$])[a-z0-9@$]{4,}\b")


def normalize(text: str) -> str:
    """Canonical form used for *matching* (never shown to the user)."""
    t = unicodedata.normalize("NFKC", text)
    t = _ZERO_WIDTH.sub("", t)
    t = t.lower().translate(_S2T)
    t = t.replace("臺", "台")
    t = _CJK_SPACED.sub("", t)
    t = _LATIN_SPACED.sub(lambda m: re.sub(r"[\s._\-*]", "", m.group(0)), t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def deleet(text: str) -> str:
    """Leet decoding for mixed alnum words such as 'p0l1tics' or 'r4z3r'.

    Spec-like tokens are kept untouched: a number followed by a short unit
    ('99wh', '5600mhz') or a short prefix followed by a number ('rtx5090',
    'ddr5', 'gen5'). Applied only for moderation matching, never retrieval.
    """
    def repl(m: re.Match) -> str:
        w = m.group(0)
        if re.fullmatch(r"\d+(?:[a-z]{1,4})", w) or re.fullmatch(r"[a-z]{1,4}\d+[a-z]?", w):
            return w  # 99wh, 5600mhz, rtx5090, ddr5, gen5, i9 ... keep as-is
        return w.translate(_LEET)
    return _LEET_WORD.sub(repl, text)


def has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text))


def detect_lang(text: str) -> str:
    """'zh', 'en' or 'mix' (used for reporting and refusal language)."""
    cjk = len(_CJK_RE.findall(text))
    latin = len(re.findall(r"[A-Za-z]{2,}", text))
    if cjk and latin:
        return "mix" if latin >= 1 and cjk >= 1 else "zh"
    return "zh" if cjk else "en"


# ---------------------------------------------------------------- tokenise
_TOKEN_RE = re.compile(f"[a-z]+|\\d+(?:\\.\\d+)?|[{_CJK}]+")
STOP_LATIN = {
    "the", "a", "an", "is", "are", "of", "to", "in", "on", "for", "and", "or", "does",
    "do", "what", "how", "which", "this", "that", "it", "its", "be", "can", "i", "me",
    "my", "you", "your", "with", "about", "please", "tell", "much", "many",
}
STOP_CJK_UNI = set("的是嗎呢了和與及嘛吧啊呀喔哦請問我你他它這那台個有多少什麼麼")
STOP_CJK_BI = {"這台", "請問", "什麼", "多少", "一下", "可以", "告訴", "我想", "知道", "是否", "有沒", "沒有", "幾個", "這個"}


def tokenize(text: str, *, normalized: bool = False) -> list[str]:
    """Mixed-language tokens: latin words, numbers, CJK unigrams + bigrams."""
    t = text if normalized else normalize(text)
    out: list[str] = []
    for tok in _TOKEN_RE.findall(t):
        if _CJK_RE.match(tok):
            for ch in tok:
                if ch not in STOP_CJK_UNI:
                    out.append(ch)
            for i in range(len(tok) - 1):
                bi = tok[i:i + 2]
                if bi not in STOP_CJK_BI:
                    out.append(bi)
        elif tok not in STOP_LATIN:
            out.append(tok)
    return out


def char_ngrams(text: str, n_min: int = 1, n_max: int = 3) -> list[str]:
    """Character n-grams over the normalised string (for hashed vectors and
    prototype similarity). Latin words contribute whole-word features too."""
    t = normalize(text)
    feats: list[str] = []
    for tok in _TOKEN_RE.findall(t):
        if _CJK_RE.match(tok):
            for n in range(n_min, n_max + 1):
                feats.extend(tok[i:i + n] for i in range(len(tok) - n + 1))
        else:
            feats.append("w:" + tok)
            padded = f"#{tok}#"
            if len(tok) > 3:
                feats.extend("c:" + padded[i:i + 3] for i in range(len(padded) - 2))
    return feats
