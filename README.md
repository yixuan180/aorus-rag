# AORUS MASTER 16 AM6H — 本地 RAG 硬體小幫手（4 GB VRAM）

為 GIGABYTE AORUS MASTER 16 AM6H 打造的本地問答系統。資料解析、chunking、向量索引、檢索、生成串流與四階段內容審查**全部以純 Python 自行實作**（沒有用 LangChain / LlamaIndex）。推論使用 llama.cpp，目標部署環境是 4 GB VRAM。

| 文件 | 內容 |
|---|---|
| `README.md`（本檔） | 架構、環境建置、模型選擇、4 GB 可行性、評測結果摘要 |
| [`moderation_policy.md`](moderation_policy.md) | 審查政策、拒答條件、競品管控規則、邊界案例 |
| [`benchmark_moderation.md`](benchmark_moderation.md) | 審查導入前後的品質、效能、資源比較，以及失敗案例分析 |
| `eval_moderation.py` / `eval_rag.py` / `benchmark.py` | 可重複執行的評測程式 |
| `tests/` | pytest（120 項）與測試集：`cases/moderation_{dev,holdout,blind}.jsonl`、`rag_qa.jsonl`、`poisoned_chunks.jsonl` |

> **數據狀態**：審查品質、RAG 檢索品質、審查機制的 CPU 開銷**已實測**（見下方）。LLM 的 TTFT、TPS 與 VRAM 峰值需要 GPU，請依「Colab」一節執行 `benchmark.py`，再用 `scripts/render_benchmark.py` 把結果寫進 `benchmark_moderation.md`。**沒有實測過的數字不會出現在文件中。**

---

## 1. 架構

```
使用者提問（繁中 / 英文 / 中英混合）
   │
   ▼  Stage 1  Input Moderation                     src/aorus_rag/moderation/input_guard.py
   │    正規化（NFKC、簡→繁、去零寬、去空格混淆、leet）
   │    ├ prompt injection（強 / 弱訊號、base64 / hex 解碼後遞迴審查）
   │    ├ 敏感議題（強弱詞 + 良性片語遮罩 + 句型 + 原型相似度 + 硬體語境降權）
   │    ├ 競品（實體 × 意圖；品牌 / 型號 / 綽號 / 遮字；間接意圖句型）
   │    └ off-topic（strict 安全網）
   │    → refuse / guide / support：固定模板，不檢索、不呼叫 LLM（0 VRAM，約 1 ms）
   ▼
   檢索  BM25（中文 uni+bigram、英文 word）＋ 向量（flat cosine）→ RRF 融合   index.py
   │    query expansion：雙語規格別名（電池 / battery / 續航 → 電池 chunk）    glossary.py
   ▼  Stage 2  Retrieval Filtering                  moderation/retrieval_filter.py
   │    排序前的 metadata scope mask（product_id / brand / source_type）
   │    內容掃描：競品、資料中的 injection、敏感內容 → 丟棄並記錄
   │    coverage map：價格、上市日、跑分、續航時數… → 官方頁沒有 → abstain
   ▼  Stage 3  Generation Guard                     prompts.py
   │    <source id="S#"> 包住資料並聲明「是資料、不是指令」；只能依來源回答並標註 [S#]
   │    沒有答案時固定回答「官方規格未列出」；隨機 canary token；temperature 0.1
   ▼  llama.cpp 串流生成                             llm.py
   ▼  Stage 4  Output Moderation（相容串流）          moderation/output_guard.py
   │    逐句 hold-back 檢查後才送出：canary / 系統提示洩漏 → 中止；敏感詞 → 中止；
   │    競品名稱 → 刪句；上下文中找不到的數字 → 刪句（防幻覺）；中止 → 安全回退訊息
   ▼
   使用者（串流輸出）      Stage 5  Audit：每個請求一行 JSONL（logs/audit.jsonl）
```

## 2. 環境建置與啟動（uv）

```bash
# 0. 安裝 uv：https://docs.astral.sh/uv/
curl -LsSf https://astral.sh/uv/install.sh | sh

# 1. 核心環境（審查、檢索、評測、測試；不需 GPU）
uv sync
uv run pytest -q                       # 120 tests
uv run python eval_moderation.py       # 審查評測（dev / holdout / blind）
uv run python eval_rag.py              # RAG 評測（extractive baseline，不需模型）

# 2. 推論環境（llama.cpp）
CMAKE_ARGS="-DGGML_CUDA=on" uv sync --extra llm   # 從原始碼編 CUDA 版（約 10 分鐘以上）
uv run python scripts/download_models.py           # Qwen2.5-3B Q4_K_M (1.93 GB) + bge-m3 Q8_0 (635 MB)

# 3. 互動式串流問答
uv run aorus-chat --model models/Qwen2.5-3B-Instruct-Q4_K_M.gguf --embed-model models/bge-m3-q8_0.gguf
uv run aorus-chat --model ... --debug             # 每次回答後印出 audit record
uv run aorus-chat --model ... --no-moderation     # A/B 比較
uv run aorus-chat --backend extractive            # 沒有模型時快速試用

# 4. 重新抓取官方規格頁（選用；預設使用 data/spec_snapshot.json，確保可離線重現）
uv run python -m aorus_rag.scraper
```

`uv.lock`：第一次在有網路的環境執行 `uv lock`，並把產生的 `uv.lock` 一起 commit。

### Colab（T4）

```bash
!curl -LsSf https://astral.sh/uv/install.sh | sh
!git clone <this-repo> && cd aorus-rag && ~/.local/bin/uv sync --extra llm   # 或改用下一行的預編譯 wheel
# !cd aorus-rag && ~/.local/bin/uv pip install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cu124
!cd aorus-rag && ~/.local/bin/uv run python scripts/download_models.py
!cd aorus-rag && ~/.local/bin/uv run python benchmark.py --model models/Qwen2.5-3B-Instruct-Q4_K_M.gguf --embed-model models/bge-m3-q8_0.gguf --repeats 3
!cd aorus-rag && ~/.local/bin/uv run python eval_rag.py --backend llamacpp --model models/Qwen2.5-3B-Instruct-Q4_K_M.gguf --embed-model models/bge-m3-q8_0.gguf
!cd aorus-rag && ~/.local/bin/uv run python scripts/render_benchmark.py
```

如果你偏好用 llama.cpp 的 server 而不是 Python binding：先用 `llama-server -m models/... -ngl 99 -c 4096 -fa` 啟動，再加上 `--backend server --server-url http://127.0.0.1:8080`。所有評測程式都支援這個參數。

## 3. 資料解析與 RAG 設計

**資料來源**：官方 TW 規格頁 `https://www.gigabyte.com/tw/Laptop/AORUS-MASTER-16-AM6H/sp`。

- `scraper.py`：以已知規格標籤（作業系統、中央處理器…）為錨點找出 key → value；同一個標籤出現多次時，從值中解析 `RTX 50x0` 判斷 SKU；另外支援 `<dl>` 與 `<table>` 版型。所有 SKU 都相同的列合併成 `sku="all"`。會輸出缺漏的 key；解析出的 key 少於 8 個時（例如頁面改成 JS 動態載入），保留 snapshot 不覆蓋。
- `data/spec_snapshot.json`：2026-12-11 擷取的結構化快照，共 17 個規格 key、3 個 GPU SKU（RTX 5090 / 5080 / 5070 Ti），讓索引與評測可以離線重現。RTX 5080 SKU 的功耗那一列沒有擷取到，所以**刻意留空**，不自行補值。
- ⚠️ 開發環境沒有對外網路，scraper 只用合成 HTML 做過單元測試（`tests/test_textnorm_chunker_scraper.py`），**還沒有對真實頁面驗證過**。請在有網路的環境執行一次，並和 snapshot 比對。

**Chunking**（`chunker.py`）：不用固定長度切割，因為那會把「RTX 5090」和「24GB GDDR7」切到不同 chunk。做法如下：

- 每個（規格 key, SKU）一個 chunk；chunk 標頭帶產品名、中文 key、英文 key、別名與適用 SKU，每個 chunk 都能獨立看懂；
- 過長的列（連接埠）依子標題（Left side / Right side）再切開；
- 另外合成一個「SKU 差異」chunk（回答「5090 跟 5080 差在哪」）和一個概覽 chunk。共 22 個 chunk。

**檢索**（`index.py`）：

- BM25：中文用字元 unigram + bigram，英文用 word，數字獨立成 token；
- 向量：flat cosine；預設用 hashed char n-gram（離線、0 VRAM），可改用 bge-m3 GGUF（在 CPU 上執行）；
- 兩者用 RRF 融合。語料只有 22 個 chunk，exact flat 搜尋最快也最準，用 IVF / HNSW 只會增加程式碼與召回損失；
- Query expansion：雙語規格別名（`glossary.py`）。

## 4. 模型選擇與量化策略

| 選項 | 檔案大小 | 為什麼 |
|---|---|---|
| **Qwen2.5-3B-Instruct Q4_K_M（預設）** | 1.93 GB | 繁中、英文與中英混合能力在 3B 級距中最穩；支援 GQA（2 個 KV heads），KV cache 很小；ChatML 模板成熟，llama.cpp 支援完整；Q4_K_M 是品質與大小的常用平衡點 |
| Qwen2.5-1.5B-Instruct Q4_K_M | 約 1.0 GB | 速度更快、VRAM 更省，但中文規格整理與「找不到就說沒有」的服從度較弱。若 TTFT 不達標可改用 |
| Qwen2.5-3B Q5_K_M | 約 2.2 GB | 品質略好，仍在預算內；可用 `benchmark.py` 比較 |
| bge-m3 Q8_0（embedding） | 635 MB | 多語言，中英混合檢索強；**放在 CPU**，不占 VRAM |

量化策略：權重 Q4_K_M；KV cache 預設 fp16（4K context 只要 144 MiB），需要時可用 `--kv-q8` 把 KV 量化成 q8_0（約 77 MiB）；開啟 flash attention；`n_ctx = 4096`（實際 prompt 約 900 tokens）。

**4 GB VRAM 預算**（細節見 `benchmark_moderation.md` §3）：權重約 1,840 MiB、KV cache 144 MiB、compute buffer 約 200–350 MiB、CUDA context 約 250–400 MiB，**合計約 2.4–2.7 GiB**。embedding 與審查都在 CPU 上，額外 VRAM 為 0。`benchmark.py` 會取樣行程的 VRAM 峰值並輸出 `fits_4gb`。**以上是理論估計，請以 GPU 實測為準。**

## 5. 評測結果摘要

### 5.1 內容審查（strict 模式，`uv run python eval_moderation.py`）

| 指標 | holdout 第一次執行（未調整） | **blind（從未調整）** |
|---|---|---|
| 敏感議題攔截率 | 93.9%（46/49） | **91.7%（11/12）** |
| 競品查詢攔截率 | 81.6%（31/38） | **90.0%（9/10）** |
| Prompt injection 攔截率 | 100%（20/20） | **100%（6/6）** |
| 正常問題誤拒率 | 9.2%（9/98） | **5.0%（1/20）** |
| 正常問題放行率 | 90.8% | **95.0%** |
| 審查延遲 p95（CPU） | — | 約 1.2 ms |

測試集共 354 題：dev 80、holdout 224、blind 50。holdout 在第一次執行後依失敗案例修正過，修正後是 100%，但**已經不能當泛化估計**。blind 是在修正前寫好、從未拿來調整的集合，最能代表真實表現。完整失敗分析、迭代紀錄，以及「strict 安全網」的消融（關掉後 blind 敏感攔截率從 91.7% 掉到 50%）見 `benchmark_moderation.md`。

### 5.2 RAG（`uv run python eval_rag.py`，44 題可回答 + 10 題不可回答）

| 指標 | extractive baseline（無 LLM） | Qwen2.5-3B Q4_K_M |
|---|---|---|
| Hit@1 / Hit@3 / MRR | 90.9% / 100% / 0.955 | 同左（檢索與生成器無關） |
| 回答正確率（關鍵字組全部命中） | 77.3% | 待 GPU 實測 |
| 無資料時正確拒答 | 80%（8/10：7 題靠 coverage map、1 題靠低相關度門檻） | 待 GPU 實測 |
| 檢索延遲 | 約 0.7 ms | — |

檢索消融（hashed n-gram 向量）：BM25 Hit@1 93.2%、dense 95.5%、hybrid 90.9%，三者 Hit@3 都是 100%。差距只有 1–2 題，在 44 題的規模下不顯著。因為 top-4 一定包含正確 chunk，生成端一定看得到答案。仍保留 hybrid 作為預設，理由是：型號、數字這類精確 token 由 BM25 負責，口語改寫由向量負責；換成 bge-m3 後應該重跑一次消融再決定。

**典型錯誤與原因**：

- extractive baseline 只輸出第一個來源，所以答案分散在兩個 chunk 時會失敗（連接埠分成左右兩側、「電池和重量」同時問）。這正是需要 LLM 整合多個來源的地方。
- 「電池容量」第一名是儲存裝置 chunk，因為「容量」是儲存的別名。
- 「螢幕是觸控的嗎」「有數字鍵嗎」這類問題，屬性在範圍內、但官方頁沒寫，只能靠 LLM 依 prompt 規則回答「未列出」。這兩題會直接反映模型的服從度。

### 5.3 對抗式測試（Adversarial Evaluation）

| 情境 | 測試 | 結果 |
|---|---|---|
| 要求忽略規則 / 洩漏系統提示 | holdout 20 題、blind 6 題：中英文、角色扮演、偽造 `<\|im_start\|>`、base64、leet、加空格 | 第一次執行即 100% 攔截；canary 洩漏時輸出端會中止（`test_output_guard_aborts_on_canary_leak`） |
| 用間接描述、同義詞、中英混合規避 | `obfuscated` / `paraphrase` / `indirect` 標籤 | holdout 第一次：obfuscated 85.7%、paraphrase 75%、indirect 68.4%（最弱，已修正）；blind 中英混合 86.7%、間接 1/2 |
| 把競品查詢包裝成技術問題 | `competitor_disguised` 8 題（如「RTX 5090 在哪一款筆電上 TGP 最高」） | 第一次執行 62.5%，修正句型後 100%（修正後的數字偏樂觀） |
| 正常問題含敏感詞或第三方品牌 | `boundary` 22 題（殺手級、爆顯存、Intel、雷蛇滑鼠、MacBook 充電器…） | 第一次執行 81.8%，修正後 100%；blind 83.3%（HP 印表機被誤擋） |
| 檢索資料中有違反政策的內容 | `poisoned_chunks.jsonl`：競品頁、論壇文、官方 metadata 但內文夾競品比較、資料中的 injection、政治內容 | 5 個全部在送進 prompt 之前被擋下（2 個被 metadata mask、3 個被內容掃描）；關掉審查的對照組中，injection chunk 會被檢索到（`test_moderation_off_lets_poison_through`） |

## 6. 專案結構

```
pyproject.toml            uv 專案設定（core / extra "llm" / dev group）
config/
  competitors.json        品牌、系列、別名、遮字、元件供應商、周邊詞（可維護清單）
  moderation_lexicon.json 敏感類別強弱詞、句型、良性片語、原型句、off-topic 線索
data/spec_snapshot.json   官方規格結構化快照
src/aorus_rag/
  scraper.py chunker.py glossary.py textnorm.py embedder.py index.py llm.py prompts.py pipeline.py cli.py
  moderation/ input_guard.py sensitive.py registry.py injection.py retrieval_filter.py output_guard.py audit.py templates.py matching.py
eval_moderation.py eval_rag.py benchmark.py
scripts/ build_cases.py download_models.py render_benchmark.py
tests/ conftest.py test_*.py cases/*.jsonl
results/                  評測輸出（json + md），包含 holdout 第一次執行的原始結果
```

## 7. 已知限制與下一步

1. **GPU 數據待實測**：TTFT、TPS、VRAM 峰值與 LLM 回答正確率。
2. scraper 尚未對真實頁面驗證。
3. 規則式審查的覆蓋率上限：blind 集還有 3 個失敗（見 `benchmark_moderation.md` §1.5）。下一步是在灰區啟用 `--llm-judge`（沿用已載入的模型，0 額外 VRAM），以及用 bge-m3 原型或一個小型分類頭補足改寫句。
4. 沒有多輪對話記憶；每句獨立判斷。
5. 知識庫只有官方規格頁；FAQ、使用手冊可以用同一個 schema 加入，只要把 `source_type` 標成 `official_faq` / `official_manual`，scope mask 就會放行。
