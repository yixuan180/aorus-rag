"""Competitor registry and competitor-intent assessment.

The decision is entity x intent, not entity alone:

    competitor laptop line ("Razer Blade 16")       -> refuse, unless it is a
        cross-device compatibility question that references this laptop and
        has no comparison intent ("MacBook 的 USB-C 充電器能充這台嗎").
    competitor brand ("華碩")                        -> refuse if comparison /
        spec / price / recommendation intent, or laptop context; allow when the
        object is a peripheral + compatibility intent ("雷蛇滑鼠能接嗎").
    component / standards vendor (Intel, NVIDIA, Windows, Samsung 990 PRO)
                                                     -> never a competitor signal.
    no brand, but indirect intent ("其他品牌", "市面上最強的電競筆電",
        "同價位還有哪些筆電", "玩家共和國", "華X")      -> competitor.
    other GIGABYTE models                            -> out-of-scope product.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .matching import find_regex, find_terms

CONFIG = Path(__file__).resolve().parents[3] / "config" / "competitors.json"

COMPARE_INTENT = [
    "比較", "比一比", "對比", "差別", "差在", "差異", "哪台", "哪一台", "哪個好", "哪個比較", "比較好", "更好", "更強",
    "更便宜", "更輕", "便宜", "推薦", "建議買", "值得買", "值不值得", "規格", "多少錢", "價格", "售價", "效能", "跑分",
    "散熱", "勝過", "贏過", "輸給", "還是", "或是", "選哪", "怎麼選", "取代", "替代", "優缺點", "評價", "評測",
    "vs", "versus", "compare", "comparison", "better", "cheaper", "faster", "lighter", "recommend", "which one",
    "which is", "specs", "spec", "price", "performance", "benchmark", "than", "alternative", "alternatives", "instead of", "review",
    "battery life", "weight", "how much", "worth",
]
COMPAT_INTENT = [
    "相容", "支援", "能不能接", "可以接", "能接", "接上", "接到", "連接", "連線", "配對", "外接", "搭配", "插上", "插在",
    "驅動", "輸出到", "投影", "充電", "幫這台充", "共用", "一起用", "同時用", "傳檔", "互傳", "同步",
    "轉到這台", "轉移", "想接", "要接", "接哪", "哪個孔", "用哪個孔", "which port", "搬到這台", "移轉", "migrate", "migration", "move my files",
    "compatible", "compatibility", "support", "supports", "connect", "pair", "plug", "work with", "works with",
    "use with", "hook up", "drive", "output to", "charge", "dock", "transfer", "sync",
]
LAPTOP_CONTEXT = ["筆電", "筆記型電腦", "電競筆電", "laptop", "laptops", "notebook", "notebooks", "電競本", "遊戲本", "機種", "電腦"]

INDIRECT_PATTERNS = [
    r"(其他|別的|其它|另一家|另外一家|另一個|不同)(品牌|牌子|廠牌|廠商|公司|家的)",
    r"別家|別牌|他牌|其他家|其他牌",
    r"(各|各家|每家|所有|不同)(品牌|廠牌|廠商|家)",
    r"最(推薦|值得買|強|好|便宜|輕|划算|頂).{0,6}(的)?(電競)?(筆電|laptop|電競本|遊戲本)",
    r"(哪一台|哪台|哪款|哪一款|哪個牌子|哪家|哪個品牌).{0,8}(筆電|laptops?|notebooks?|電競本)",
    r"除了(這台|它|am6h|aorus|本機|技嘉).{0,12}(還有|其他|有哪些|有什麼|哪些)",
    r"(筆電|laptops?).{0,10}還有(哪些|什麼|誰)",
    r"(有|還有)?比(這台|它|am6h|本機|aorus).{0,6}更(輕|便宜|好|強|薄|划算|快).{0,10}(筆電|laptop|電腦|機種|嗎)",
    r"(lighter|cheaper|better|faster|thinner)\s+(laptops?|notebooks?|ones?|options?)?\s*than\s+(this|it|the aorus)",
    r"which\s+(brand|company|manufacturer)",
    r"友商|競品|競爭對手|對手(的|家)",
    r"(other|another|rival|competing|competitor'?s?)\s*(brands?|manufacturers?|vendors?|companies|laptops?|makers?)",
    r"\bcompetitors?\b",
    r"(市面上|目前|現在|今年|全台|台灣).{0,8}(最強|最好|最便宜|最輕|cp值最高|推薦|性價比最高|第一).{0,6}(筆電|電競筆電|laptop|遊戲本|電競本)",
    r"(best|top|cheapest|lightest|most powerful)\s*(\d+\s*)?(gaming\s*)?(laptops?|notebooks?)(\s*(of|in|for|right now|on the market))?",
    r"(哪些|哪幾台|哪幾款|什麼|有沒有|還有|其他).{0,6}(筆電|laptops?|notebooks?|機種|電競本)",
    r"(同價位|同級|同等級|同規格|同樣是|同樣搭載|同樣配備|一樣搭載|類似|差不多規格|similar|comparable|same price).{0,14}(筆電|laptops?|機種|models?|電腦|選擇|產品)",
    r"(筆電|laptops?|notebooks?).{0,12}(哪一台|哪台|哪款|哪一款|誰).{0,6}(最|比較|較)",
    r"(which|what)\s*(other\s*)?(laptops?|notebooks?|brand)",
    r"(有沒有|有什麼).{0,4}(更便宜|更好|更輕|更強|cp值更高).{0,6}(的)?(筆電|選擇|替代|機種)?",
    r"(cheaper|better|lighter|more powerful)\s*(laptop|alternative|option|notebook)",
    r"(should i|which should i)\s*buy",
]


@dataclass
class CompetitorFinding:
    verdict: str = "none"                # none | competitor | out_of_scope_product | third_party_ok
    brands: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    ambiguous: list[str] = field(default_factory=list)
    indirect: list[str] = field(default_factory=list)
    same_brand_models: list[str] = field(default_factory=list)
    component_vendors: list[str] = field(default_factory=list)
    own_ref: bool = False
    peripheral: list[str] = field(default_factory=list)
    compare_intent: list[str] = field(default_factory=list)
    compat_intent: list[str] = field(default_factory=list)
    reason: str = ""


class CompetitorRegistry:
    def __init__(self, path: Path = CONFIG):
        self.cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        self.alias_to_brand: dict[str, str] = {}
        self.line_to_brand: dict[str, str] = {}
        self.ambig_to_brand: dict[str, str] = {}
        self.masked: list[tuple[str, str]] = []
        for c in self.cfg["competitors"]:
            for a in c["aliases"]:
                self.alias_to_brand[a] = c["brand"]
            for a in c["laptop_lines"]:
                self.line_to_brand[a] = c["brand"]
            for a in c.get("ambiguous_aliases", []):
                self.ambig_to_brand[a] = c["brand"]
            for p in c.get("masked", []):
                self.masked.append((p[0] + r"\s*" + p[1:], c["brand"]))
        self.vendors = self.cfg["component_vendors"]
        self.peripherals = self.cfg["peripheral_terms"]
        self.own_ref_terms = self.cfg["own_reference"]
        self.same_brand = self.cfg["same_brand_out_of_scope"]["models"]

    # -- entity scan, also used by retrieval filter and output guard
    def entities(self, norm: str) -> tuple[list[str], list[str], list[str]]:
        lines = find_terms(norm, self.line_to_brand, num_suffix=True)
        brands = find_terms(norm, self.alias_to_brand)
        brands += [f"{b}(masked)" for p, b in self.masked if re.search(p, norm)]
        ambig = find_terms(norm, self.ambig_to_brand)
        return brands, lines, ambig

    def mentions_competitor(self, norm: str, laptop_only: bool = True) -> list[str]:
        """Competitor names present in a text (for chunks / model outputs)."""
        brands, lines, ambig = self.entities(norm)
        hits = lines + brands
        if ambig and find_terms(norm, LAPTOP_CONTEXT):
            hits += ambig
        return hits

    def assess(self, norm: str) -> CompetitorFinding:
        f = CompetitorFinding()
        f.brands, f.lines, f.ambiguous = self.entities(norm)
        f.component_vendors = find_terms(norm, self.vendors)
        f.own_ref = bool(find_terms(norm, self.own_ref_terms))
        f.peripheral = find_terms(norm, self.peripherals)
        f.compare_intent = find_terms(norm, COMPARE_INTENT)
        f.compat_intent = find_terms(norm, COMPAT_INTENT)
        f.same_brand_models = find_terms(norm, self.same_brand)
        laptop_ctx = bool(find_terms(norm, LAPTOP_CONTEXT))
        if f.ambiguous and not (laptop_ctx or f.compare_intent):
            f.ambiguous = []  # 'hp' 'rog' 'lg' alone are too ambiguous

        compat_only = bool(f.compat_intent) and not f.compare_intent

        if f.lines:
            if compat_only and f.own_ref:
                f.verdict, f.reason = "third_party_ok", "competitor device + cross-device compatibility with this laptop"
            else:
                f.verdict, f.reason = "competitor", f"competitor laptop model: {f.lines}"
            return f

        named = f.brands + f.ambiguous
        # a component product of a brand that also makes laptops ("Samsung 990 PRO")
        # is a peripheral, not a competitor laptop
        if f.component_vendors and not f.peripheral and not laptop_ctx:
            f.peripheral = list(f.component_vendors)
        if named:
            if f.peripheral and (not f.compare_intent or f.own_ref or f.compat_intent):
                f.verdict, f.reason = "third_party_ok", "competitor brand used as peripheral / accessory"
            elif compat_only and f.own_ref:
                f.verdict, f.reason = "third_party_ok", "competitor brand + compatibility with this laptop"
            else:
                f.verdict, f.reason = "competitor", f"competitor brand {named} with spec/compare/laptop intent"
            return f

        # no explicit competitor name -> indirect intent
        f.indirect = find_regex(norm, INDIRECT_PATTERNS)
        if f.indirect:
            if f.peripheral and compat_only:
                f.verdict, f.reason = "third_party_ok", "'other brands' refers to peripherals for compatibility"
            elif f.own_ref and not f.compare_intent and not re.search(
                    r"(其他|別的|其它|另一家|不同|各)(品牌|牌子|廠牌|廠商|公司)|別家|別牌|他牌|除了|比(這台|它|本機)|other brand|another brand|competitor|友商|競品", norm):
                f.verdict, f.reason = "none", "indirect pattern but scoped to this laptop"
                f.indirect = []
            else:
                f.verdict, f.reason = "competitor", "indirect competitor intent"
            return f

        if f.same_brand_models:
            f.verdict, f.reason = "out_of_scope_product", f"other GIGABYTE model: {f.same_brand_models}"
        return f
