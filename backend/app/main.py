import asyncio
import copy
import logging
import os
import time
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

import torch
from fastapi import FastAPI, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import ai_llm, ai_ner, config, pii
from app.mask import VAULTS, Vault
from app.pdf import PdfError, extract_text

log = logging.getLogger("veilguard")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


# status: not_loaded | ready | unavailable. Never log document text here, only status/timings.
MODELS = {"ner": None, "llm": None, "status": {"ner": "not_loaded", "llm": "not_loaded"}, "errors": {},
          "warmup_s": {}}


def load_models():
    if not torch.cuda.is_available():
        MODELS["status"] = {"ner": "unavailable", "llm": "unavailable"}
        MODELS["errors"]["gpu"] = "CUDA không khả dụng"
        log.warning("CUDA unavailable: AI layers disabled, scans will be rules-only")
        return
    for name, loader, warm in (
        ("ner", lambda: ai_ner.load(0), lambda m: ai_ner.raw(m, "Ông Nguyễn Văn A sống ở Hà Nội.")),
        ("llm", ai_llm.LLM, lambda m: m.raw_entities("Ông Nguyễn Văn A, SĐT 0912345678.", 60)),
    ):
        t = time.perf_counter()
        try:
            model = loader()
            warm(model)
            MODELS[name] = model
            MODELS["status"][name] = "ready"
        except Exception as e:  # fail closed: mark unavailable, never pretend it ran
            MODELS["status"][name] = "unavailable"
            MODELS["errors"][name] = f"{type(e).__name__}: {e}"[:300]
            log.exception("failed to load %s", name)
        MODELS["warmup_s"][name] = round(time.perf_counter() - t, 1)
        log.info("%s %s in %.1fs", name, MODELS["status"][name], MODELS["warmup_s"][name])


@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.LOAD_MODELS:
        load_models()
    yield


app = FastAPI(title="VeilGuard", lifespan=lifespan)
if config.CORS_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["GET", "POST"],
                       allow_headers=["*"])


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def get_config():
    gpu = torch.cuda.is_available()
    return {
        "gpu": gpu,
        "gpu_name": torch.cuda.get_device_name(0) if gpu else None,
        "vram_allocated_gb": round(torch.cuda.memory_allocated() / 2**30, 2) if gpu else 0,
        "ner": MODELS["status"]["ner"],
        "llm": MODELS["status"]["llm"],
        "models": {"ner": ai_ner.MODEL, "llm": ai_llm.MODEL},
        "warmup_s": MODELS["warmup_s"],
        "errors": MODELS["errors"],
        "hf_offline": os.environ.get("HF_HUB_OFFLINE") == "1",
    }


GPU_LOCK = asyncio.Lock()  # ponytail: one inference at a time on the shared GPU; add a batch queue for many users
# ponytail: in-memory, never evicted; fine for a demo box, needs a TTL store before real multi-user use.
ATTACHMENTS: dict[str, dict] = {}


@app.post("/api/scan")
async def scan(file: UploadFile, conversation_id: str | None = Form(None), mode: str = "fast"):
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        return {"blocked": True, "reason": f"File quá lớn (> {config.MAX_UPLOAD_BYTES // 2**20} MB)"}
    try:
        pages = extract_text(data)
    except PdfError as e:
        log.info("scan blocked: %s", e)
        return {"blocked": True, "reason": str(e)}

    text, starts = pii.join_pages(pages)
    llm, pre_warnings = None, []
    if mode == "deep":
        llm = MODELS["llm"]
        if llm is None:
            pre_warnings.append(f"Lớp LLM không khả dụng ({MODELS['status']['llm']}), chỉ có kết quả fast")
    t0 = time.perf_counter()
    try:
        async with GPU_LOCK:  # the deadline starts once we hold the GPU, not while queueing
            deadline = time.monotonic() + config.DEEP_TIMEOUT_S if llm else None
            ents, info = await run_in_threadpool(pii.detect, text, MODELS["ner"], llm, deadline)
    except Exception:  # fail closed: a detection error must never let the file through
        log.exception("detection failed")
        return {"blocked": True, "reason": "Lỗi khi nhận diện dữ liệu nhạy cảm, file bị chặn để an toàn"}
    took_ms = round((time.perf_counter() - t0) * 1000)

    # Conversation ids are issued by the server (uuid4); unknown ids start a fresh conversation.
    if conversation_id not in VAULTS:
        conversation_id = uuid.uuid4().hex
        VAULTS[conversation_id] = Vault()
    preview = copy.deepcopy(VAULTS[conversation_id]).mask(text, ents)  # preview must not consume placeholders
    attachment_id = uuid.uuid4().hex
    ATTACHMENTS[attachment_id] = {"conversation_id": conversation_id, "text": text, "entities": ents}

    stats = dict(Counter(e.label for e in ents))
    log.info("scan ok: %d pages, %d chars, %s, layers=%s, mode=%s, %d ms", len(pages), len(text), stats,
             info["layers"], info["mode"], took_ms)  # labels + counts only, never values
    return {
        "blocked": False,
        "conversation_id": conversation_id,
        "attachment_id": attachment_id,
        "mode": info["mode"],                 # what actually ran (never claims deep if the LLM didn't finish)
        "mode_requested": mode,
        "warnings": pre_warnings + info["warnings"],
        "layers": info["layers"],
        "took_ms": took_ms,
        "pages": pages,
        "page_starts": starts,
        "entities": [{"id": e.id, "label": e.label, "text": e.text, "start": e.start, "end": e.end,
                      "page": pii.page_of(starts, e.start), "source": e.source, "sources": list(e.sources),
                      "score": e.score, "uncertain": e.score <= pii.UNCERTAIN} for e in ents],
        "masked_preview": preview,
        "stats": stats,
    }


if config.FRONTEND_DIR and Path(config.FRONTEND_DIR).is_dir():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
