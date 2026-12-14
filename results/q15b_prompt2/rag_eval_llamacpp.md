### RAG eval — backend `llama.cpp:Qwen2.5-1.5B-Instruct-Q4_K_M.gguf`

| Metric | Value |
|---|---|
| backend | llama.cpp:Qwen2.5-1.5B-Instruct-Q4_K_M.gguf |
| n_answerable | 44 |
| n_unanswerable | 10 |
| top_k | 4 |
| hit@1 | 0.9545 |
| hit@3 | 1.0 |
| hit@4 | 1.0 |
| mrr | 0.9773 |
| answer_accuracy | 0.7955 |
| false_abstain_rate | 0.0909 |
| no_answer_accuracy | 1.0 |
| retrieval_ms_mean | 2.15 |
| ttft_ms_mean | 369.9 |
| ttft_raw_ms_mean | 185.2 |
| tps_mean | 98.98 |
| embedder | hashed-ngram-2048 |

Retrieval ablation (embedder `hashed-ngram-2048`):

| mode | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| bm25 | 0.9318 | 1.0 | 0.9659 |
| dense | 0.9545 | 1.0 | 0.9773 |
| hybrid | 0.9545 | 1.0 | 0.9773 |

#### Failure / imperfect-rank cases (10)

| id | question | gold rank | answer ok | retrieved (top-k) |
|---|---|---|---|---|
| q03 | CPU 有幾核心幾執行緒 | 1 | False | 中央處理器, 概覽, 重量, 作業系統 |
| q12 | 螢幕尺寸和比例 | 2 | True | 尺寸, 概覽, 顯示器, 顯示晶片/RTX 5080 |
| q22 | Maximum SSD capacity? | 1 | False | 儲存裝置, 電池, 安全裝置, SKU差異 |
| q24 | 鍵程多少 | 1 | False | 鍵盤種類, 顯示晶片/RTX 5080, 中央處理器, 顯示晶片/RTX 5070 Ti |
| q27 | Is there an SD card reader? | 1 | False | 連接埠, 中央處理器, 鍵盤種類, 顯示晶片/RTX 5070 Ti |
| q30 | 喇叭規格 | 1 | False | 音效, SKU差異, 概覽, 連接埠 |
| q32 | Wi-Fi 是第幾代 | 1 | False | 通訊, 視訊鏡頭, 顯示器, 作業系統 |
| q35 | 支援 Windows Hello 人臉辨識嗎 | 2 | False | 作業系統, 視訊鏡頭, 重量, 通訊 |
| q36 | 有 TPM 嗎 | 1 | False | 安全裝置, 儲存裝置, 電池, 重量 |
| q41 | 機身是什麼顏色 | 1 | False | 顏色, 中央處理器, 視訊鏡頭, 作業系統 |
