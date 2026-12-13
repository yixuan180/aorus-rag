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
| answer_accuracy | 0.6364 |
| false_abstain_rate | 0.3182 |
| no_answer_accuracy | 1.0 |
| retrieval_ms_mean | 2.309 |
| ttft_ms_mean | 425.9 |
| ttft_raw_ms_mean | 216.6 |
| tps_mean | 92.48 |
| embedder | hashed-ngram-2048 |

Retrieval ablation (embedder `hashed-ngram-2048`):

| mode | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| bm25 | 0.9318 | 1.0 | 0.9659 |
| dense | 0.9545 | 1.0 | 0.9773 |
| hybrid | 0.9545 | 1.0 | 0.9773 |

#### Failure / imperfect-rank cases (18)

| id | question | gold rank | answer ok | retrieved (top-k) |
|---|---|---|---|---|
| q03 | CPU 有幾核心幾執行緒 | 1 | False | 中央處理器, 概覽, 重量, 作業系統 |
| q06 | RTX 5090 版的顯存多大 | 1 | False | 顯示晶片/RTX 5090, 顯示晶片/RTX 5080, 顯示晶片/RTX 5070 Ti, 尺寸 |
| q08 | 5090 版本的最大顯示功耗是多少瓦 | 1 | False | 顯示晶片/RTX 5090, 顯示晶片/RTX 5080, 顯示晶片/RTX 5070 Ti, SKU差異 |
| q09 | 5070 Ti 的 TGP | 1 | False | 顯示晶片/RTX 5070 Ti, 顯示晶片/RTX 5080, SKU差異, 顯示晶片/RTX 5090 |
| q10 | 5080 版本 AI Boost 時脈 | 1 | False | 顯示晶片/RTX 5080, 中央處理器, 顯示晶片/RTX 5090, SKU差異 |
| q12 | 螢幕尺寸和比例 | 2 | True | 尺寸, 概覽, 顯示器, 顯示晶片/RTX 5080 |
| q16 | 螢幕峰值亮度 | 1 | False | 顯示器, 概覽, 顯示晶片/RTX 5090, 顯示晶片/RTX 5080 |
| q17 | 有支援 G-SYNC 嗎 | 1 | False | 顯示器, 概覽, 顯示晶片/RTX 5080, 顯示晶片/RTX 5090 |
| q22 | Maximum SSD capacity? | 1 | False | 儲存裝置, 電池, 安全裝置, SKU差異 |
| q24 | 鍵程多少 | 1 | False | 鍵盤種類, 顯示晶片/RTX 5080, 中央處理器, 顯示晶片/RTX 5070 Ti |
| q26 | HDMI 是哪個版本 | 1 | False | 連接埠, SKU差異, 顯示晶片/RTX 5070 Ti, 顯示晶片/RTX 5080 |
| q28 | 有網路孔 RJ-45 嗎 | 1 | False | 通訊, 連接埠, 視訊鏡頭, 作業系統 |
| q30 | 喇叭規格 | 1 | False | 音效, SKU差異, 概覽, 連接埠 |
| q31 | Does it support Dolby Atmos? | 1 | False | 音效, 連接埠, 視訊鏡頭, 鍵盤種類 |
| q32 | Wi-Fi 是第幾代 | 1 | False | 通訊, 視訊鏡頭, 顯示器, 作業系統 |
| q35 | 支援 Windows Hello 人臉辨識嗎 | 2 | True | 作業系統, 視訊鏡頭, 重量, 通訊 |
| q36 | 有 TPM 嗎 | 1 | False | 安全裝置, 儲存裝置, 電池, 重量 |
| q44 | 右邊的 Type-C 是 Thunderbolt 幾 | 1 | False | 連接埠, 顯示晶片/RTX 5070 Ti, 中央處理器, 鍵盤種類 |
