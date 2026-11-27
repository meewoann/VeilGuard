import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import torch
from fastapi import FastAPI, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import ai_llm, ai_ner, config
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


@app.post("/api/scan")
async def scan(file: UploadFile):
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        return {"blocked": True, "reason": f"File quá lớn (> {config.MAX_UPLOAD_BYTES // 2**20} MB)"}
    try:
        pages = extract_text(data)
    except PdfError as e:
        log.info("scan blocked: %s", e)
        return {"blocked": True, "reason": str(e)}
    log.info("scan ok: %d pages, %d chars", len(pages), sum(map(len, pages)))
    return {"blocked": False, "pages": pages}


if config.FRONTEND_DIR and Path(config.FRONTEND_DIR).is_dir():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
