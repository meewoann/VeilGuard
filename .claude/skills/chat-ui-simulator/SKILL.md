---
name: chat-ui-simulator
description: Build the VeilGuard test UI, a generic AI-chat interface (sidebar, message list, composer with PDF attach) that intercepts PDF uploads, shows detected PII for review, and sends only the masked version. Use when working on frontend/index.html, frontend/app.js, frontend/style.css, the interception modal, or the payload inspector.
---

# Chat UI simulator

Plain HTML + CSS + vanilla JS in `frontend/`, served by FastAPI (`StaticFiles`). No build step, no npm, no framework. Three files: `index.html`, `app.js`, `style.css`.

## Look

The familiar AI-chat layout, with **our own branding** ("VeilGuard Chat", shield icon). Don't copy any vendor's logo, name, fonts or exact colors.

```
┌────────────┬──────────────────────────────────────────┬──────────────┐
│ + New chat │  [AI] Xin chào, tôi có thể giúp gì?      │ Payload      │
│            │                                          │ inspector    │
│ Chat 1     │        [User] 📄 hop_dong.pdf  🛡 12 mục │ (toggle)     │
│ Chat 2     │        Tóm tắt hợp đồng này giúp tôi     │              │
│            │  [AI] Hợp đồng giữa [Customer_1] và ...  │ exact JSON   │
│            │       (👁 Hiện dữ liệu thật)             │ sent to AI   │
│            ├──────────────────────────────────────────┤              │
│ Mode: mock │  📎 [ Nhập tin nhắn...            ] ➤    │              │
└────────────┴──────────────────────────────────────────┴──────────────┘
```

- Centered message column (max-width ~760px), user bubbles right, AI messages left with no bubble. Composer pinned to the bottom with auto-growing textarea; Enter sends, Shift+Enter is a newline.
- Light/dark via CSS variables + `prefers-color-scheme`.
- Render AI markdown minimally (paragraphs, **bold**, lists, `code`). Use a small CDN lib (`marked` pinned version) or about 20 lines of regex. **Escape HTML first**: AI output and PDF text are untrusted, so never `innerHTML` raw strings.
- Streaming: read `fetch()` response body as a stream (`response.body.getReader()`) and append text chunks.

## The interception flow (the core of the demo)

1. User clicks 📎 or drags a PDF onto the composer → **nothing goes to the AI yet**.
2. `POST /api/scan` (multipart: file + conversation_id) → server extracts, detects, returns
   `{blocked, reason?, pages, entities:[{id,label,text,start,end,page}], masked_preview, stats}`.
3. If `blocked` (scan/encrypted/corrupt): red modal "VeilGuard đã chặn file này" + reason. Only option: close.
4. Else show the **review modal**: "Phát hiện 12 thông tin nhạy cảm trong hop_dong.pdf"
   - Left: original text with each entity highlighted by label color; click toggles mask on/off (false positive).
   - Each highlight shows **who found it**: 🤖 NER · 🧠 LLM · 📏 rule · 🔁 propagated (+ score on hover). A filter bar can toggle each layer's findings on/off, which demonstrates live what the AI adds over rules.
   - Scan progress: show `fast` results immediately with a "🧠 AI đang phân tích ngữ cảnh…" bar, then merge in `deep` results when they arrive (new LLM-only findings flash briefly).
   - Select any text → "Ẩn thêm" popover with a label dropdown (manual add).
   - Right: live masked preview (what the AI will see).
   - Summary chips per label: `Customer ×3`, `IdentityNumber ×2`, …
   - Buttons: **"Gửi bản đã ẩn danh"** (primary) and **"Hủy"**. There is no "send original": the gateway would re-mask it anyway.
5. Attachment chip in the composer shows `📄 file.pdf · 🛡 12 đã ẩn`. User types the question, sends.
6. `POST /api/chat` with `{conversation_id, message, attachment_id?, overrides}`. The server masks everything (typed text too) and passes it to the **simulated cloud AI** (below).
7. AI reply renders **masked by default** with placeholder pills. A per-message toggle "👁 Hiện dữ liệu thật" swaps to the unmasked text the server returned. Unmasking happens server-side; the client gets both versions.

## Chat AI

The web build (`frontend/local/gateway.js`) sends masked messages to the chat proxy (`proxy/`, Cloudflare Pages Function, see README). The Python backend and `?assistant=echo|local` use a simulated provider: nothing is sent to any real service. Modes via `VEILGUARD_ASSISTANT`:
- `echo` (default): a canned reply that **quotes back what it received**, e.g. "Tôi đã nhận tài liệu 2 trang. Các bên: [Customer_1] (CCCD [IdentityNumber_1]), [Customer_2]…" followed by the received payload summary. Deterministic, good for tests.
- `local` (optional, nice for demos): reuse the already-loaded local Qwen model to actually answer the masked question. This proves the AI can still do useful work on anonymized text. System prompt: bracketed `[Label_N]` tokens are placeholders, keep them verbatim, never guess real values.

Stream the reply as newline-delimited JSON (`{"type":"delta","text":...}` … `{"type":"done","masked":...,"display":...,"payload":...}`) via `StreamingResponse`; the UI reads `response.body.getReader()`.

## Payload inspector

A right panel (toggle) showing the **exact JSON** the gateway sent to the LLM for the last turn: system prompt, masked messages. This is how a tester proves no raw PII left. Add a red banner if any value from the current vault appears in it (client-side check for the demo; the real guarantee is the server leak test).

## As built (step 4)

- Review preview comes from `POST /api/preview {attachment_id, overrides}`: the server's exact masked text, computed on a copy of the vault. Never compute placeholders client-side.
- Layer filter = "what if this layer didn't exist": entities found only by hidden layers turn red **LỌT** in the original and appear raw in the preview; the send button is disabled until every layer is back on.
- `/api/chat` runs a leak guard on the outgoing payload (known multi-word/numeric values) and answers 422 instead of sending.
- `backend/scripts/ui_smoke.py` (Playwright + system Chrome, `backend/requirements-dev.txt`) drives the whole demo; run it after any UI change, with `make dev` running. Stop the dev server before `make test`: both load the models and two copies don't fit in 12 GB VRAM.

## Misc

- Sidebar conversations kept in `localStorage` (display copies only, wrapped in try/catch). The server vault is the source of truth for masking.
- Sidebar badges from `GET /api/config`: detection mode (`deep: NER + Qwen3-4B + rules` / `fast`), GPU status, assistant mode (`echo` / `local`).
- Accessibility basics: buttons are `<button>`, modal traps focus and closes on Esc, highlights have `title` with the label, color is not the only cue (label text on hover/chips).
- Label colors: a fixed map in `app.js`, one per label in the `vn-pii-detection` table.
