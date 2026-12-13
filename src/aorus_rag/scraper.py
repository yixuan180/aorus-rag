"""Fetch and parse the official AORUS MASTER 16 AM6H spec page.

Usage:
    uv run python -m aorus_rag.scraper                 # fetch live page
    uv run python -m aorus_rag.scraper --html page.html  # parse a saved page

Output: data/specs.json, same schema as data/spec_snapshot.json.

Parsing strategy (no site-specific CSS selectors are hard-coded, because
vendor markup changes often):
  1. Anchor on the known spec labels (作業系統, 中央處理器, ...). For every
     element whose own text equals a label, the value is the text of the next
     sibling element (or the parent's next sibling), split into lines.
  2. If a label appears more than once (one block per SKU, or a "顯示差異"
     comparison block), each occurrence becomes a separate record and the SKU
     is inferred from an "RTX 50xx" string inside its value.
  3. Generic fallbacks for <dl>/<dt>/<dd> and <table> <th>/<td> layouts.
Rows that are identical across SKUs collapse to sku="all".
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from .glossary import SPEC_KEY_ALIASES

URL = "https://www.gigabyte.com/tw/Laptop/AORUS-MASTER-16-AM6H/sp"
LABELS = list(SPEC_KEY_ALIASES.keys())
SKU_RE = re.compile(r"RTX\W*(50\d0(?:\s*Ti)?)", re.I)
ROOT = Path(__file__).resolve().parents[2]


def fetch(url: str = URL, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (aorus-rag spec indexer; contact: candidate)",
        "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _lines(el: Tag) -> list[str]:
    for br in el.find_all("br"):
        br.replace_with("\n")
    text = el.get_text("\n")
    out = [re.sub(r"\s+", " ", ln).strip() for ln in text.split("\n")]
    return [ln for ln in out if ln]


def _value_after(label_el: Tag) -> list[str]:
    for cand in (label_el.find_next_sibling(), label_el.parent.find_next_sibling() if label_el.parent else None):
        if isinstance(cand, Tag):
            vals = _lines(cand)
            if vals and vals[0] not in LABELS:
                return vals
    return []


def parse(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    for s in soup(["script", "style", "noscript"]):
        s.decompose()

    raw: list[tuple[str, list[str]]] = []
    # 1) label-anchored
    for el in soup.find_all(True):
        own = el.get_text(" ", strip=True)
        if own in LABELS and len(el.find_all(True)) <= 2:
            vals = _value_after(el)
            if vals:
                raw.append((own, vals))
    # 2) generic dl / table fallbacks
    if not raw:
        for dt in soup.find_all("dt"):
            k = dt.get_text(" ", strip=True)
            dd = dt.find_next_sibling("dd")
            if k in LABELS and dd:
                raw.append((k, _lines(dd)))
        for tr in soup.find_all("tr"):
            cells = tr.find_all(["th", "td"])
            if len(cells) >= 2 and cells[0].get_text(strip=True) in LABELS:
                for c in cells[1:]:
                    raw.append((cells[0].get_text(strip=True), _lines(c)))
    return _collapse(raw + _gpu_rows_from_blocks(raw))


MAX_LINES = 20

FOOTNOTE = re.compile(r"\*\*|\*[A-Za-z]|https?://")

GPU_LINE = re.compile(r"GeForce RTX\W*50\d0")
GPU_ATTR = re.compile(r"GDDR|Graphics Power|Boost|May vary", re.I)


def _gpu_rows_from_blocks(raw: list[tuple[str, list[str]]]) -> list[tuple[str, list[str]]]:
    """各 SKU 的顯示卡規格只出現在整頁大區塊裡：找到 GPU 型號那行，往下收集 GPU 相關的行。"""
    rows = []
    for _, vals in raw:
        if len(vals) <= MAX_LINES:
            continue
        for i, line in enumerate(vals):
            if GPU_LINE.search(line):
                block = [line]
                for nxt in vals[i + 1:]:
                    if not GPU_ATTR.search(nxt):
                        break
                    block.append(nxt)
                rows.append(("顯示晶片", block))
    return rows

def _collapse(raw: list[tuple[str, list[str]]]) -> list[dict]:
    """每個 (規格, SKU) 只留一筆：過濾掉整頁大容器，並保留最完整的候選。"""
    best: dict[tuple[str, str], dict] = {}
    for key, vals in raw:
        vals = [v for v in vals if not FOOTNOTE.match(v)]
        if len(vals) > MAX_LINES:
            continue  # 抓到包含整份規格表的外層容器
        sku = "all"
        m = SKU_RE.search(" ".join(vals))
        if m and key == "顯示晶片":
            num = re.sub(r"\s*ti$", " Ti", m.group(1), flags=re.I)
            sku = f"RTX {num}"
        cur = best.get((key, sku))
        if cur is None or len(vals) > len(cur["values"]):
            best[(key, sku)] = {"key": key, "sku": sku, "values": vals}
    order = {k: i for i, k in enumerate(LABELS)}
    return sorted(best.values(), key=lambda r: (order.get(r["key"], 99), r["sku"]))


def build_doc(specs: list[dict]) -> dict:
    skus = sorted({r["sku"] for r in specs if r["sku"] != "all"}, reverse=True)
    return {
        "product_id": "aorus-master-16-am6h",
        "product_name": "GIGABYTE AORUS MASTER 16 AM6H",
        "brand": "GIGABYTE",
        "source_url": URL,
        "retrieved_at": date.today().isoformat(),
        "extraction_note": "Parsed by aorus_rag.scraper from the live page.",
        "skus": skus,
        "specs": specs,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="parse a saved HTML file instead of fetching")
    ap.add_argument("--out", default=str(ROOT / "data" / "specs.json"))
    a = ap.parse_args(argv)
    html = Path(a.html).read_text(encoding="utf-8") if a.html else fetch()
    specs = parse(html)
    found = {r["key"] for r in specs}
    missing = [k for k in LABELS if k not in found]
    if len(found) < 8:
        print(f"[scraper] only {len(found)} spec keys parsed; page layout may be JS-rendered. "
              "Keeping data/spec_snapshot.json as the source of truth.", file=sys.stderr)
        return 1
    Path(a.out).write_text(json.dumps(build_doc(specs), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[scraper] wrote {len(specs)} rows ({len(found)} keys) to {a.out}; missing keys: {missing or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
