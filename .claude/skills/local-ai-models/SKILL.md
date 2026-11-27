---
name: local-ai-models
description: Load and run VeilGuard's on-device AI models, a Vietnamese NER transformer and a local LLM (Qwen3-4B-Instruct), for PII detection on the GPU. Use when writing backend/app/ai_ner.py or backend/app/ai_llm.py, installing ML dependencies, debugging model loading/CUDA/VRAM/latency, tuning the LLM prompt, or chunking long documents.
---

# Local AI models

**Everything runs on this machine.** The point of VeilGuard is that raw PII never leaves, so detection must not call any cloud AI. Models are downloaded once, then the app runs with `HF_HUB_OFFLINE=1`.

## Hardware & what was measured (2026-11-28, on this machine)

RTX 3060 12 GB · 31 GB RAM · torch 2.14 + CUDA preinstalled system-wide.

Benchmark on a fake Vietnamese loan contract with 11 sensitive items (`docs/README.md` has the table):

| Layer | Model | Caught | Latency | VRAM |
|---|---|---|---|---|
| NER | `NlpHUST/ner-vietnamese-electra-base` | both names (incl. ALL-CAPS, rare surname "Khổng"), address parts | ~50 ms | ~0.5 GB |
| LLM | `Qwen/Qwen3-4B-Instruct-2507` fp16 | 8/11: IDs, phone, email, bank, DOB, **health, income**; all spans verbatim | 5.1 s / ~1k chars | 7.7 GB |
| Rules | `vn-pii-detection/patterns.py` | all structured IDs + anchored address | <1 ms | none |

The LLM **missed a full name and the address** that NER caught, and NER can't see health or income. That is why the pipeline is an ensemble (see `vn-pii-detection`).

Rejected: GLiNER (`urchade/gliner_multi_pii-v1`). It missed Vietnamese names unless the label was exactly `person`, missed CCCD and address, and the LLM covers its zero-shot labels better.

## Install (quirks of this machine)

Everything goes in the project `.venv` (`.venv/bin/pip install -r requirements.txt`, see `CLAUDE.md`). `requirements.txt` pins `torch==2.14.0` from the cu130 index (driver 595 supports CUDA 13).
- Why a venv: outside it, the old system Pillow (`PIL.Image.Resampling` missing), brotli (HF downloads crash with `process() takes no keyword arguments`) and pytest (`_pytest.scope` missing) broke imports.
- Don't use `device_map=` (needs `accelerate`); use `.to("cuda")`.
- Both models are already in `~/.cache/huggingface/hub`. `backend/scripts/download_models.py` only fetches what's missing.

## NER layer (`backend/app/ai_ner.py`)

```python
from transformers import pipeline
ner = pipeline("token-classification", model="NlpHUST/ner-vietnamese-electra-base",
               aggregation_strategy="simple", device=0)
for e in ner(text):            # {'entity_group': 'PERSON'|'LOCATION'|'ORGANIZATION'|'MISCELLANEOUS', 'score', 'start', 'end'}
    span = text[e["start"]:e["end"]]
```
- `PERSON` → `Customer`.
- `LOCATION`: merge adjacent LOCATION spans separated only by `, ` into one candidate. Count it as `Address` only if the merged span has ≥ 2 parts **or** contains a house-level marker (`số`, `ngõ`, `ngách`, `hẻm`, `tổ`, `thôn`, `ấp`, a digit). A lone "Hà Nội" / "TP Huế" is public, not PII.
- `ORGANIZATION`: not masked by default (policy flag `mask_orgs`).
- Model max length is 512 tokens. Chunk by paragraph to ≤ ~1500 chars and shift offsets back.

## LLM layer (`backend/app/ai_llm.py`)

Verified snippet (greedy decoding, JSON out):

```python
import json, torch
from transformers import AutoModelForCausalLM, AutoTokenizer
NAME = "Qwen/Qwen3-4B-Instruct-2507"
tok = AutoTokenizer.from_pretrained(NAME)
model = AutoModelForCausalLM.from_pretrained(NAME, dtype=torch.float16).to("cuda")

def llm_entities(chunk: str) -> list[dict]:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": chunk}]
    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True).to("cuda")
    out = model.generate(**ids, max_new_tokens=600, do_sample=False)
    raw = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
    try:
        return json.loads(raw[raw.index("{"):raw.rindex("}") + 1])["entities"]
    except (ValueError, KeyError):
        return []          # caller logs "llm_parse_fail"; NER + rules still cover the chunk
```

System prompt (the version that produced the benchmark):

```
Bạn là bộ lọc dữ liệu nhạy cảm (PII) cho văn bản tiếng Việt. Trả về DUY NHẤT một JSON:
{"entities":[{"label":..., "text":...}]}
label thuộc: Customer (tên người, kể cả tên gọi tắt như "anh Anh" nếu chỉ người đã nêu), IdentityNumber,
Phone, Email, BankAccount, TaxCode, Address (địa chỉ cụ thể của cá nhân, không phải tên tỉnh/thành đứng riêng),
DateOfBirth, Health (bệnh, tình trạng sức khỏe), Income (thu nhập, lương cá nhân).
"text" phải được chép NGUYÊN VĂN từ văn bản. Không đưa tên công ty, ngân hàng, bệnh viện, cơ quan nhà nước, địa danh công cộng.
```

**Never trust LLM output blindly:**
- **Verbatim check:** keep an entity only if `text` occurs in the chunk. Map it to offsets by finding every occurrence. This doubles as the hallucination filter.
- **Label check:** if the LLM says `IdentityNumber`/`Phone`/`Email` but the span fails the rules-layer format, keep it masked but relabel to `Sensitive` (recall first).
- Unknown labels → `Sensitive`.

## Performance

- Load both models **once** at startup (FastAPI lifespan), then warm up with a dummy call. Loading takes ~10 s; the first generate is slow.
- Wrap inference in a single `asyncio.Lock` and run it in `run_in_threadpool`, because the GPU is shared. `# ponytail: one request at a time; batch queue if concurrent users matter`.
- LLM cost is ~5 s per 1k-char chunk, so a 5-page PDF takes ~30–60 s. Options, in order:
  1. Scan modes: `fast` (rules + NER, under 1 s) and `deep` (+ LLM). The UI shows the fast result immediately, then upgrades when deep finishes.
  2. Batched generation: left-pad and generate 4–8 chunks at once (`tok.padding_side="left"`), for large throughput gains on GPU.
  3. Only if still too slow: llama.cpp / vLLM server with a quantized model.
- If CUDA is unavailable, fall back to `fast` mode and report `llm: unavailable` in `/api/config`. Never silently skip the LLM while claiming deep scan.
