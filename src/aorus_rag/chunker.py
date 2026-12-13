"""Spec-aware chunking.

Why not fixed-size windows: a spec page is a list of key -> values records.
Splitting by characters would cut "24GB GDDR7" away from "RTX 5090" and lose
the key a value belongs to. Instead:

* one chunk per (spec key, SKU) record; header carries product, Chinese key,
  English key name and SKU so every chunk is self-describing;
* long records (e.g. 連接埠 with left/right side) are split on their own
  sub-headers ("Left side:" / "Right side:"), each sub-chunk keeps the header;
* one synthetic "SKU comparison" chunk for the rows that differ between SKUs,
  so "5080 和 5090 版差在哪" has a single best chunk;
* one overview chunk with the most-asked fields.

Each chunk carries metadata used by the retrieval-stage policy filter.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .glossary import KEY_EN_NAME, SPEC_KEY_ALIASES

MAX_VALUES_PER_CHUNK = 20


@dataclass
class Chunk:
    id: str
    text: str
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def _cid(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:10]


def _header(product: str, key: str, sku: str) -> str:
    sku_txt = "全系列 / all SKUs" if sku == "all" else f"{sku} 版本 / {sku} SKU"
    aliases = ", ".join(a for a in SPEC_KEY_ALIASES.get(key, [])[:6] if a != key)
    return f"[{product}] {key} ({KEY_EN_NAME.get(key, key)}; {aliases}) — 適用 {sku_txt}"


def _split_values(values: list[str]) -> list[list[str]]:
    if len(values) <= MAX_VALUES_PER_CHUNK:
        return [values]
    groups, cur = [], []
    for v in values:
        if v.rstrip().endswith(":") and cur:
            groups.append(cur)
            cur = []
        cur.append(v)
    if cur:
        groups.append(cur)
    return groups


def chunk_specs(doc: dict) -> list[Chunk]:
    product = doc["product_name"].replace("GIGABYTE ", "")
    base_meta = {
        "product_id": doc["product_id"],
        "brand": doc.get("brand", "GIGABYTE"),
        "source_url": doc["source_url"],
        "source_type": "official_spec_page",
    }
    chunks: list[Chunk] = []
    for row in doc["specs"]:
        key, sku, values = row["key"], row["sku"], row["values"]
        for part_i, part in enumerate(_split_values(values)):
            body = "\n".join(f"- {v}" for v in part)
            text = f"{_header(product, key, sku)}\n{body}"
            chunks.append(Chunk(
                id=_cid(doc["product_id"], key, sku, str(part_i)),
                text=text,
                meta={**base_meta, "kind": "spec", "key": key, "sku": sku, "part": part_i},
            ))

    # SKU comparison chunk
    differing = [r for r in doc["specs"] if r["sku"] != "all"]
    if differing:
        lines = [f"[{product}] SKU 差異比較 (SKU comparison / 有哪些版本 / 版本差異 / GPU options / which versions / 5090 vs 5080 vs 5070 Ti) — 各版本僅下列規格不同，其餘規格相同"]
        for r in differing:
            lines.append(f"- {r['sku']} 版 {r['key']}: " + "; ".join(r["values"]))
        chunks.append(Chunk(id=_cid(doc["product_id"], "sku-diff"), text="\n".join(lines),
                            meta={**base_meta, "kind": "sku_diff", "key": "SKU差異", "sku": "all", "part": 0}))

    # overview chunk
    pick = {"中央處理器", "顯示器", "記憶體", "電池", "重量", "尺寸"}
    lines = [f"[{product}] 產品概覽 (overview / 主要規格 / key specs) — 可選 GPU 版本: {', '.join(doc.get('skus', []))}"]
    for r in doc["specs"]:
        if r["key"] in pick and r["sku"] == "all":
            lines.append(f"- {r['key']} ({KEY_EN_NAME[r['key']]}): {r['values'][0] if r['key'] != '顯示器' else ' '.join(r['values'][:2])}")
    chunks.append(Chunk(id=_cid(doc["product_id"], "overview"), text="\n".join(lines),
                        meta={**base_meta, "kind": "overview", "key": "概覽", "sku": "all", "part": 0}))
    return chunks


def load_doc(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
