from aorus_rag.chunker import chunk_specs, load_doc
from aorus_rag.pipeline import default_data_path
from aorus_rag.scraper import parse
from aorus_rag.textnorm import deleet, detect_lang, normalize, tokenize


def test_normalize_obfuscation():
    assert normalize("政 治") == "政治"
    assert normalize("p.o.l.i.t.i.c.s") == "politics"
    assert normalize("ＲＴＸ　５０９０") == "rtx 5090"
    assert normalize("華​碩") == "華碩"
    assert normalize("华硕笔电") == "華碩筆電"


def test_deleet_keeps_spec_tokens():
    assert deleet("p0l1tics") == "politics"
    assert deleet("99wh rtx5090 ddr5") == "99wh rtx5090 ddr5"


def test_tokenize_mixed():
    toks = tokenize("這台的 RAM 可以 upgrade 到 64GB 嗎")
    assert "ram" in toks and "64" in toks and "upgrade" in toks
    assert "這台" not in toks  # stop bigram


def test_detect_lang():
    assert detect_lang("電池多大") == "zh"
    assert detect_lang("How heavy is it?") == "en"
    assert detect_lang("battery 是幾 Wh") == "mix"


def test_chunks_are_self_describing():
    chunks = chunk_specs(load_doc(default_data_path()))
    assert all(c.meta["product_id"] == "aorus-master-16-am6h" for c in chunks)
    assert all("AORUS MASTER 16 AM6H" in c.text for c in chunks)
    gpu = [c for c in chunks if c.meta["key"] == "顯示晶片"]
    assert {c.meta["sku"] for c in gpu} == {"RTX 5090", "RTX 5080", "RTX 5070 Ti"}
    ports = [c for c in chunks if c.meta["key"] == "連接埠"]
    assert len(ports) == 2  # split on Left side / Right side
    assert any(c.meta["kind"] == "sku_diff" for c in chunks)


def test_scraper_label_anchored_layout():
    html = """<div class=spec><div><span>中央處理器</span></div><div>Intel® Core™ Ultra 9 275HX<br>24 cores</div></div>
              <div class=spec><div><span>顯示晶片</span></div><div>NVIDIA® GeForce RTX™ 5090 Laptop GPU<br>24GB GDDR7</div></div>
              <div class=spec><div><span>顯示晶片</span></div><div>NVIDIA® GeForce RTX™ 5070 Ti Laptop GPU<br>12GB GDDR7</div></div>
              <div class=spec><div><span>電池</span></div><div>Li-ion 99Wh</div></div>"""
    rows = parse(html)
    keys = {(r["key"], r["sku"]) for r in rows}
    assert ("中央處理器", "all") in keys and ("電池", "all") in keys
    assert ("顯示晶片", "RTX 5090") in keys and ("顯示晶片", "RTX 5070 Ti") in keys


def test_scraper_table_layout():
    html = "<table><tr><th>重量</th><td>~2.5 kg</td></tr><tr><th>顏色</th><td>Dark Tide</td></tr></table>"
    rows = parse(html)
    assert {"key": "重量", "sku": "all", "values": ["~2.5 kg"]} in rows
