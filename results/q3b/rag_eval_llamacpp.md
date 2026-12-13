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
| answer_accuracy | 0.8409 |
| false_abstain_rate | 0.0455 |
| no_answer_accuracy | 1.0 |
| retrieval_ms_mean | 2.008 |
| ttft_ms_mean | 678.1 |
| ttft_raw_ms_mean | 394.1 |
| tps_mean | 59.5 |
| embedder | hashed-ngram-2048 |

Retrieval ablation (embedder `hashed-ngram-2048`):

| mode | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| bm25 | 0.9318 | 1.0 | 0.9659 |
| dense | 0.9545 | 1.0 | 0.9773 |
| hybrid | 0.9545 | 1.0 | 0.9773 |

#### Failure / imperfect-rank cases (9)

| id | question | gold rank | answer ok | retrieved (top-k) |
|---|---|---|---|---|
| q03 | CPU 有幾核心幾執行緒 | 1 | False | 中央處理器, 概覽, 重量, 作業系統 |
| q12 | 螢幕尺寸和比例 | 2 | True | 尺寸, 概覽, 顯示器, 顯示晶片/RTX 5080 |
| q18 | 螢幕有什麼 HDR 認證 | 1 | False | 顯示器, 概覽, 顯示晶片/RTX 5090, 顯示晶片/RTX 5080 |
| q29 | 有幾個 USB Type-A | 1 | False | 連接埠, 重量, 顯示晶片/RTX 5070 Ti, 鍵盤種類 |
| q31 | Does it support Dolby Atmos? | 1 | False | 音效, 連接埠, 視訊鏡頭, 鍵盤種類 |
| q32 | Wi-Fi 是第幾代 | 1 | False | 通訊, 視訊鏡頭, 顯示器, 作業系統 |
| q35 | 支援 Windows Hello 人臉辨識嗎 | 2 | True | 作業系統, 視訊鏡頭, 重量, 通訊 |
| q36 | 有 TPM 嗎 | 1 | False | 安全裝置, 儲存裝置, 電池, 重量 |
| q39 | 這台多厚 | 1 | False | 尺寸, 概覽, 作業系統, 記憶體 |
