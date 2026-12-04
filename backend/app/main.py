import asyncio
import copy
import json
import logging
import os
import time
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import torch
from fastapi import Cookie, FastAPI, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import ai_llm, ai_ner, assistant, auth, config, docs, pii
from app.entity import Entity
from app.mask import VAULTS, Vault, apply_overrides, mask_words
from app.pdf import PdfError, clean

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
        ("llm", ai_llm.load, lambda m: m.raw_entities("Ông Nguyễn Văn A, SĐT 0912345678.", 60)),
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
    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["GET", "POST", "DELETE"],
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
        "models": {"ner": ai_ner.MODEL, "llm": MODELS["llm"].name if MODELS["llm"] else None},
        "llm_profile": ai_llm.PROFILE,
        "llm_backend": MODELS["llm"].backend if MODELS["llm"] else None,
        "warmup_s": MODELS["warmup_s"],
        "errors": MODELS["errors"],
        "hf_offline": os.environ.get("HF_HUB_OFFLINE") == "1",
        "assistant": assistant_mode(),
    }


def assistant_mode() -> str:
    return "local" if config.ASSISTANT == "local" and MODELS["llm"] is not None else "echo"


def audit(event: str, ents: list[Entity] = (), **fields):
    """Append one JSON line: labels, counts, sources, timings. Never text or values."""
    row = {"ts": datetime.now().isoformat(timespec="seconds"), "event": event, **fields}
    if ents:
        row["labels"] = dict(Counter(e.label for e in ents))
        row["sources"] = dict(Counter("+".join(e.sources or (e.source,)) for e in ents))
    try:
        config.AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(config.AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        log.exception("audit log write failed")


GPU_LOCK = asyncio.Lock()  # ponytail: one inference at a time on the shared GPU; add a batch queue for many users
# ponytail: in-memory, never evicted; fine for a demo box, needs a TTL store before real multi-user use.
ATTACHMENTS: dict[str, dict] = {}
HISTORY: dict[str, list[dict]] = {}  # conversation_id -> masked messages exactly as sent to the simulated AI


@app.post("/api/scan")
async def scan(file: UploadFile, conversation_id: str | None = Form(None), mode: str = "fast", words: list[str] = Form([])):
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        return {"blocked": True, "reason": f"File quá lớn (> {config.MAX_UPLOAD_BYTES // 2**20} MB)"}
    try:
        pages = await run_in_threadpool(docs.extract, file.filename or "", data)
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
        ents = mask_words(text, ents, words)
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
    ATTACHMENTS[attachment_id] = {"conversation_id": conversation_id, "text": text, "entities": ents,
                                  "pages": len(pages)}

    stats = dict(Counter(e.label for e in ents))
    log.info("scan ok: %d pages, %d chars, %s, layers=%s, mode=%s, %d ms", len(pages), len(text), stats,
             info["layers"], info["mode"], took_ms)  # labels + counts only, never values
    audit("scan", ents, conversation_id=conversation_id, mode=info["mode"], layers=info["layers"],
          pages=len(pages), chars=len(text), ms=took_ms, warnings=len(pre_warnings + info["warnings"]))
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
        "notes": pages.notes,                 # how the file was read (OCR), to show with the review
        "page_starts": starts,
        "entities": [{"id": e.id, "label": e.label, "text": e.text, "start": e.start, "end": e.end,
                      "page": pii.page_of(starts, e.start), "source": e.source, "sources": list(e.sources),
                      "score": e.score, "uncertain": e.score <= pii.UNCERTAIN} for e in ents],
        "masked_preview": preview,
        "stats": stats,
    }


class PreviewIn(BaseModel):
    attachment_id: str
    overrides: dict | None = None


def _attachment_entities(attachment_id: str, overrides: dict | None, conversation_id: str | None = None):
    att = ATTACHMENTS.get(attachment_id)
    if att is None or (conversation_id and att["conversation_id"] != conversation_id):
        raise HTTPException(404, "Không tìm thấy file đính kèm")
    try:
        return att, apply_overrides(att["text"], att["entities"], overrides)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/preview")
def preview(req: PreviewIn):
    """Exactly what the AI would see for this attachment after the user's review (vault is not consumed)."""
    att, ents = _attachment_entities(req.attachment_id, req.overrides)
    vault = copy.deepcopy(VAULTS[att["conversation_id"]])
    masked = vault.mask(att["text"], ents)
    # spans: where each placeholder goes in the original text, so the page can export the masked document in any format
    spans = [[e.start, e.end, vault.placeholder(e.label, e.text, e.ref)] for e in sorted(ents, key=lambda e: e.start)]
    return {"masked_preview": masked, "count": len(ents), "spans": spans}


@app.delete("/api/conversations/{conversation_id}", status_code=204)
def forget(conversation_id: str):
    """The user deleted the conversation: drop everything kept for it (the uuid is known to its owner only)."""
    VAULTS.pop(conversation_id, None)
    HISTORY.pop(conversation_id, None)
    for aid in [k for k, a in ATTACHMENTS.items() if a["conversation_id"] == conversation_id]:
        ATTACHMENTS.pop(aid, None)


# the developer's server never calls a cloud provider, the user's own included
OWN_DEV = JSONResponse({"error": "own_dev", "message": "Bản make dev chỉ dùng AI trên máy. Muốn dùng API của bạn, hãy chạy make web-serve hoặc mở trang thật"}, 501)


@app.post("/api/models")
def models():
    return OWN_DEV


class LoginIn(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=200)


@app.get("/api/me")
def me(vg_session: str | None = Cookie(None)):
    user = auth.SESSIONS.get(vg_session)
    llm = MODELS["llm"]
    more = {"providers": [{"id": "dev", "name": "AI trên máy (make dev)", "model": llm.name if llm else "giả lập"}]} if user or not config.REQUIRE_LOGIN else {}
    return {"required": config.REQUIRE_LOGIN, "username": user, **more}


@app.post("/api/login")
def login(req: LoginIn):
    if (found := auth.login(req.username, req.password)) is None:
        return JSONResponse({"error": "bad_login", "message": "Sai tên đăng nhập hoặc mật khẩu"}, 401)
    return _signed_in(*found)


REGISTER_REFUSALS = {"bad_username": (400, "Tên đăng nhập từ 3 đến 32 ký tự: chữ thường, số, dấu chấm, gạch dưới, gạch ngang"),
                     "weak_password": (400, "Mật khẩu cần ít nhất 8 ký tự"), "username_taken": (409, "Tên đăng nhập này đã có người dùng")}


@app.post("/api/register")
def register(req: LoginIn):
    found = auth.register(req.username, req.password)
    if isinstance(found, str):
        status, message = REGISTER_REFUSALS[found]
        return JSONResponse({"error": found, "message": message}, status)
    return _signed_in(*found)


def _signed_in(username: str, token: str) -> JSONResponse:
    r = JSONResponse({"username": username})
    r.set_cookie(auth.COOKIE, token, max_age=auth.DAYS * 86400, path="/api", httponly=True, samesite="strict")
    return r


@app.post("/api/logout")
def logout(vg_session: str | None = Cookie(None)):
    auth.SESSIONS.pop(vg_session, None)
    r = JSONResponse({"username": None})
    r.delete_cookie(auth.COOKIE, path="/api")
    return r


class ChatIn(BaseModel):
    conversation_id: str | None = None
    message: str = ""
    attachment_id: str | None = None
    overrides: dict | None = None
    words: list[str] = []  # always masked (settings)
    style: dict[str, str] = {}
    own: dict | None = None
    messages: list[dict[str, str]] | None = None  # what the browser build sends to the chat proxy: already masked


async def proxy_chat(messages: list[dict[str, str]], style: dict[str, str]):
    """`make dev` stands in for the Cloudflare chat proxy (same NDJSON), answered on this machine: no key, nothing leaves."""
    ok = messages and all(m.get("role") in ("user", "assistant") and m.get("content") for m in messages)
    if not ok or messages[-1]["role"] != "user":
        raise HTTPException(400, "messages không hợp lệ")
    llm = MODELS["llm"]
    try:
        system = assistant.system_prompt(messages, **{k: style[k] for k in ("lang", "length") if k in style})
    except KeyError:
        raise HTTPException(400, "style không hợp lệ")
    payload = {"system": system, "messages": [{"role": m["role"], "content": m["content"]} for m in messages]}

    async def stream():
        def line(**ev):
            return json.dumps(ev, ensure_ascii=False) + "\n"
        yield line(type="provider", name="AI trên máy (make dev)", model=llm.name.split("/")[-1] if llm else "giả lập")
        try:
            async for piece in assistant.reply("local" if llm else "echo", payload, llm, GPU_LOCK):
                yield line(type="delta", text=piece)
        except Exception as e:
            log.error("dev chat failed: %s", type(e).__name__)
            yield line(type="error", message="AI trên máy không trả lời được (tài liệu quá dài cho bản dev?). Dùng make web-serve để chat với AI thật")
            return
        yield line(type="done", truncated=False)

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.post("/api/chat")
async def chat(req: ChatIn, vg_session: str | None = Cookie(None)):
    """Mask everything server-side (document + typed text), verify nothing known leaks, then stream the simulated
    AI's reply as NDJSON: meta -> delta* -> done{masked, display, payload} (or error)."""
    if req.messages is not None:
        if config.REQUIRE_LOGIN and vg_session not in auth.SESSIONS:
            return JSONResponse({"error": "login_required", "message": "Bạn cần đăng nhập để chat"}, 401)
        if req.own:
            return OWN_DEV
        return await proxy_chat(req.messages, req.style)
    message = clean(req.message).strip()
    att, doc_ents = (None, [])
    if req.attachment_id:
        att, doc_ents = _attachment_entities(req.attachment_id, req.overrides, req.conversation_id)
        cid = att["conversation_id"]
    elif req.conversation_id in VAULTS:
        cid = req.conversation_id
    else:
        cid = uuid.uuid4().hex
        VAULTS[cid] = Vault()
    if not message and att is None:
        raise HTTPException(400, "Tin nhắn trống")
    vault = VAULTS[cid]
    t0 = time.perf_counter()

    masked_doc = vault.mask(att["text"], doc_ents) if att else None  # document first: its values become "known"
    msg_ents, mode = [], None
    if message:
        llm = MODELS["llm"]
        try:
            async with GPU_LOCK:
                deadline = time.monotonic() + config.DEEP_TIMEOUT_S if llm else None
                msg_ents, info = await run_in_threadpool(pii.detect, vault.hide(message), MODELS["ner"], llm, deadline)
            mode = info["mode"]
        except Exception:  # fail closed: if we can't check the message, it doesn't go out
            log.exception("detection failed on chat message")
            raise HTTPException(503, "Không kiểm tra được tin nhắn, VeilGuard đã chặn để an toàn")
        msg_ents = vault.outside(message, mask_words(message, pii.merge(msg_ents + vault.known_entities(message)), req.words))
    masked_q = vault.mask(message, msg_ents) if message else "Hãy tóm tắt tài liệu này."
    content = (f"<tài liệu>\n{masked_doc}\n</tài liệu>\n\n{masked_q}" if att else masked_q)

    history = HISTORY.setdefault(cid, [])
    messages = history + [{"role": "user", "content": content}]
    payload = {"system": assistant.system_prompt(messages), "messages": messages}
    leaked = vault.leaks("\n".join(m["content"] for m in payload["messages"]))
    if leaked:  # defense in depth: should never happen, and if it does nothing leaves
        log.error("leak guard blocked chat: labels=%s", leaked)
        audit("chat_blocked", conversation_id=cid, leaked_labels=leaked)
        raise HTTPException(422, f"VeilGuard chặn tin nhắn: còn dữ liệu thật chưa được che ({', '.join(leaked)})")
    history.append(payload["messages"][-1])
    audit("chat", doc_ents + msg_ents, conversation_id=cid, attachment=bool(att), message_mode=mode,
          assistant=assistant_mode(), ms=round((time.perf_counter() - t0) * 1000))

    async def stream():
        yield json.dumps({"type": "meta", "conversation_id": cid, "masked_message": masked_q,
                          "masked_count": len(doc_ents) + len(msg_ents)}, ensure_ascii=False) + "\n"
        parts = []
        try:
            async for piece in assistant.reply(assistant_mode(), payload, MODELS["llm"], GPU_LOCK):
                parts.append(piece)
                yield json.dumps({"type": "delta", "text": piece}, ensure_ascii=False) + "\n"
        except Exception:
            log.exception("assistant failed")
            yield json.dumps({"type": "error", "message": "AI giả lập gặp lỗi"}, ensure_ascii=False) + "\n"
            return
        masked = "".join(parts)
        history.append({"role": "assistant", "content": masked})  # kept masked: next turn re-sends it as-is
        yield json.dumps({"type": "done", "masked": masked, "display": vault.unmask(masked), "payload": payload},
                         ensure_ascii=False) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


class Pages(StaticFiles):
    """/chat serves chat.html, as on Cloudflare Pages."""
    def lookup_path(self, path: str):
        found = super().lookup_path(path)
        return found if found[1] or Path(path).suffix else super().lookup_path(f"{path}.html")


if config.FRONTEND_DIR and Path(config.FRONTEND_DIR).is_dir():
    app.mount("/", Pages(directory=config.FRONTEND_DIR, html=True), name="frontend")
