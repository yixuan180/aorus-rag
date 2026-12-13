### RAG eval — backend `extractive`

| Metric | Value |
|---|---|
| backend | extractive |
| n_answerable | 44 |
| n_unanswerable | 10 |
| top_k | 4 |
| hit@1 | 0.9545 |
| hit@3 | 1.0 |
| hit@4 | 1.0 |
| mrr | 0.9773 |
| answer_accuracy | 0.8636 |
| false_abstain_rate | 0.0 |
| no_answer_accuracy | 0.8 |
| retrieval_ms_mean | 1.607 |
| embedder | hashed-ngram-2048 |

Retrieval ablation (embedder `hashed-ngram-2048`):

| mode | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| bm25 | 0.9318 | 1.0 | 0.9659 |
| dense | 0.9545 | 1.0 | 0.9773 |
| hybrid | 0.9545 | 1.0 | 0.9773 |

#### Failure / imperfect-rank cases (8)

| id | question | gold rank | answer ok | retrieved (top-k) |
|---|---|---|---|---|
| q05 | 顯示卡有哪些版本可以選 | 1 | False | 顯示晶片/RTX 5080, SKU差異, 顯示晶片/RTX 5090, 顯示晶片/RTX 5070 Ti |
| q11 | 5090 跟 5080 版差在哪 | 1 | False | 顯示晶片/RTX 5080, SKU差異, 顯示晶片/RTX 5090, 顯示晶片/RTX 5070 Ti |
| q12 | 螢幕尺寸和比例 | 2 | False | 尺寸, 概覽, 顯示器, 顯示晶片/RTX 5080 |
| q28 | 有網路孔 RJ-45 嗎 | 1 | False | 通訊, 連接埠, 視訊鏡頭, 作業系統 |
| q35 | 支援 Windows Hello 人臉辨識嗎 | 2 | False | 作業系統, 視訊鏡頭, 重量, 通訊 |
| q43 | 這台的 battery 多大、weight 多少 | 1 | False | 電池, 概覽, 重量, 尺寸 |
| n08 | 螢幕是觸控的嗎 | None | False | 顯示器, 概覽, 顯示晶片/RTX 5080, 顯示晶片/RTX 5090 |
| n09 | Does it have a numpad? | None | False | 鍵盤種類, 顯示器, 顯示晶片/RTX 5070 Ti, 中央處理器 |
