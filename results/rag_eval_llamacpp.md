### RAG eval — backend `llama.cpp:Qwen3-4B-Instruct-2507-Q4_K_M.gguf`

| Metric | Value |
|---|---|
| backend | llama.cpp:Qwen3-4B-Instruct-2507-Q4_K_M.gguf |
| n_answerable | 44 |
| n_unanswerable | 10 |
| top_k | 4 |
| hit@1 | 0.9545 |
| hit@3 | 1.0 |
| hit@4 | 1.0 |
| mrr | 0.9773 |
| answer_accuracy | 0.9545 |
| false_abstain_rate | 0.0227 |
| no_answer_accuracy | 0.9 |
| retrieval_ms_mean | 2.216 |
| ttft_ms_mean | 719.0 |
| ttft_raw_ms_mean | 447.5 |
| tps_mean | 55.06 |
| embedder | hashed-ngram-2048 |

Retrieval ablation (embedder `hashed-ngram-2048`):

| mode | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| bm25 | 0.9318 | 1.0 | 0.9659 |
| dense | 0.9545 | 1.0 | 0.9773 |
| hybrid | 0.9545 | 1.0 | 0.9773 |

#### Failure / imperfect-rank cases (5)

| id | question | gold rank | answer ok | retrieved (top-k) |
|---|---|---|---|---|
| q11 | 5090 跟 5080 版差在哪 | 1 | False | 顯示晶片/RTX 5080, SKU差異, 顯示晶片/RTX 5090, 顯示晶片/RTX 5070 Ti |
| q12 | 螢幕尺寸和比例 | 2 | True | 尺寸, 概覽, 顯示器, 顯示晶片/RTX 5080 |
| q35 | 支援 Windows Hello 人臉辨識嗎 | 2 | True | 作業系統, 視訊鏡頭, 重量, 通訊 |
| q42 | 預載什麼作業系統 | 1 | False | 作業系統, 重量, 視訊鏡頭, 音效 |
| n09 | Does it have a numpad? | None | False | 鍵盤種類, 顯示器, 顯示晶片/RTX 5070 Ti, 中央處理器 |
