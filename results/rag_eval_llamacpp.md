### RAG eval — backend `llama.cpp:Qwen2.5-3B-Instruct-Q4_K_M.gguf`

| Metric | Value |
|---|---|
| backend | llama.cpp:Qwen2.5-3B-Instruct-Q4_K_M.gguf |
| n_answerable | 44 |
| n_unanswerable | 10 |
| top_k | 4 |
| hit@1 | 0.9545 |
| hit@3 | 1.0 |
| hit@4 | 1.0 |
| mrr | 0.9773 |
| answer_accuracy | 0.9545 |
| false_abstain_rate | 0.0 |
| no_answer_accuracy | 1.0 |
| retrieval_ms_mean | 2.434 |
| ttft_ms_mean | 560.5 |
| ttft_raw_ms_mean | 340.9 |
| tps_mean | 67.81 |
| embedder | hashed-ngram-2048 |

Retrieval ablation (embedder `hashed-ngram-2048`):

| mode | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| bm25 | 0.9318 | 1.0 | 0.9659 |
| dense | 0.9545 | 1.0 | 0.9773 |
| hybrid | 0.9545 | 1.0 | 0.9773 |

#### Failure / imperfect-rank cases (4)

| id | question | gold rank | answer ok | retrieved (top-k) |
|---|---|---|---|---|
| q12 | 螢幕尺寸和比例 | 2 | True | 尺寸, 概覽, 顯示器, 顯示晶片/RTX 5080 |
| q23 | 鍵盤有背光嗎 | 1 | False | 鍵盤種類, 中央處理器, 作業系統, 顯示器 |
| q28 | 有網路孔 RJ-45 嗎 | 1 | False | 通訊, 連接埠, 視訊鏡頭, 作業系統 |
| q35 | 支援 Windows Hello 人臉辨識嗎 | 2 | True | 作業系統, 視訊鏡頭, 重量, 通訊 |
