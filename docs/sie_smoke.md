# SIE Live Smoke Test

| Model | Operation | Latency (ms) | Verified Output Shape |
| --- | --- | --- | --- |
| `docling` | `pdf_to_markdown` | 1890 | `len=801` |
| `BAAI/bge-m3` | `embed` | 378 | `shape=(2, 1024)` |
| `tencent/R3-rerank-0.6b` | `rerank` | 434 | `top={'item_id': 'W-SHA-A', 'score': 0.7723667621612549, 'rank': 0}` |
| `urchade/gliner_multi-v2.1` | `ner` | 407 | `count=0` |
| `Qwen/Qwen3Guard-Gen-4B` | `guard_text` | 459 | `verdict=Safe` |
| `zai-org/GLM-OCR` | `ocr_image` | 871 | `len=261` |
| `openai/whisper-large-v3-turbo` | `transcribe` | 1523 | `len=85` |
