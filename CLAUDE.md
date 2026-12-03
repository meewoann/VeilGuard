# VeilGuard

Gateway dùng AI chạy trên máy để chặn tài liệu (PDF, Word, Excel, PowerPoint, văn bản) chứa dữ liệu nhạy cảm trước khi gửi lên AI: NER + LLM local (lõi) + rules (lưới an toàn) → thay bằng `[Label_N]` → gửi bản ẩn danh cho AI giả lập → khôi phục trong câu trả lời. Kèm UI chat mô phỏng để demo.

Bản public chạy **hoàn toàn trên trình duyệt** (`frontend/local/`, Transformers.js WebGPU/WASM, Cloudflare Pages); backend Python là baseline (`/chat?api=server`). Logic trong `frontend/local/pipeline.js` là port 1:1 của `backend/app`: sửa một bên thì sửa cả bên kia, `make test-web` phải xanh.

- Kế hoạch + tiến độ: `docs/README.md`. Mỗi ngày làm 1 step (`docs/step-N-*.md`) qua skill `veilguard-daily-step`.
- Trả lời người dùng bằng tiếng Việt.

## Git
- **Tuân theo `CONTRIBUTING.md`** (nhánh theo việc, không commit thẳng lên main = `master`, merge `--no-ff` khi test + eval xanh).
- **Chỉnh sửa gì cũng commit** (mỗi commit một thay đổi logic, prefix `feat:/fix:/test:/docs:/chore:/refactor:`, message tiếng Anh, test xanh trước khi commit).
- Remote: GitHub `meewoann/VeilGuard` (**public**). Chỉ push `master` khi người dùng bảo; không bao giờ commit secret (repo public).
- File sinh ra không commit: `.venv/`, `.env`, `logs/`, PDF fixture + `expected.json` (test tự sinh lại).

## Cấu trúc
```
backend/    app/ (FastAPI: main, config, pdf, ai_ner, ai_llm, …) · tests/ · fixtures/ · scripts/ · requirements.txt
frontend/   index.html (landing) · anonymize.html · chat.html (+ app.js, dialogs.js, style.css): HTML/JS thuần, backend serve hoặc host riêng
docs/       kế hoạch + tiến độ          .claude/skills/   skill của dự án
Makefile    setup · models · dev · serve · test · test-fast · fixtures
.env.example  mọi cấu hình qua biến môi trường (backend/app/config.py)
```

## Chạy
- **Luôn dùng `.venv`**, không cài gì bằng `pip3 install --user` (`~/.local` dùng chung với ROS). `make setup` tạo venv (máy thiếu ensurepip, không có sudo: pip được khởi tạo từ wheel).
- `make dev` (127.0.0.1:8000; `/api/chat` nhận cả định dạng proxy, Qwen trên máy trả lời, không gọi cloud) · `make serve` (0.0.0.0, người khác trong mạng truy cập) · `make test` · `make test-fast` (không cần GPU).
- Tốc độ lớp LLM: `VEILGUARD_LLM_PROFILE=fast` (llama.cpp Q8, cần `make setup-gguf`, tự lùi về `hf-fast` nếu thiếu) · `hf-fast` · `baseline`. Đo: `make bench PROFILE=…` (tắt dev server trước). Kết quả và lý do trong `PERF_REPORT.md`.
- Model (cache ở `~/.cache/huggingface`): `NlpHUST/ner-vietnamese-electra-base`, `Qwen/Qwen3-4B-Instruct-2507` (fp16 + GGUF Q8 của bartowski). Makefile đặt sẵn `HF_HUB_OFFLINE=1`.
- UI: `.venv/bin/pip install -r backend/requirements-dev.txt` một lần, rồi `.venv/bin/python backend/scripts/ui_smoke.py` khi `make dev` đang chạy (Chrome headless chạy hết kịch bản demo). Tắt dev server trước `make test`: 2 bản model không vừa 12 GB VRAM.
- Bản trình duyệt: `make setup-web` (Node 22 vào `.tools/`, máy chỉ có node 12) · `make test-web` · `make web-serve` (8080, `wrangler pages dev` trên dist/, áp `_headers` như Pages: test CSP phải qua đây, server tĩnh thường không gửi header) · `make web` (dist/) · `make deploy` → https://veilguard.pages.dev. LLM của trình duyệt = Qwen3-0.6B fine-tune (`backend/distill/`, `docs/step-6-*.md`), trọng số ở `frontend/models/VeilGuard` (không commit); prompt phải khớp `distill/prompt.py`. Đọc file: `docs.py` ↔ `local/docs.js` (port 1:1). OCR: `ocr.py` ↔ `local/ocr.js` (model `frontend/assets/ocr/`, đo bằng `eval_ocr.py`, `docs/step-7-ocr.md`). Cache/PWA: `cache_check.py` (đo mở lại ≤ 15 s). E2E: `ui_smoke.py` (GPU, cần DISPLAY=:1: Chrome headless trên Linux chỉ có GPU phần mềm) · `--no-gpu` · `--server`. Model NER ONNX: `backend/scripts/export_ner_onnx.py`. Chrome Linux/NVIDIA không có `shader-f16` → LLM chạy q4.
- Ngôn ngữ và cài đặt: `frontend/prefs.js` (mọi trang). Chữ giao diện viết tiếng Việt; bản Anh ở `data-en` (landing, login, hộp cài đặt) hoặc bảng `frontend/en.js` (dịch lúc hiển thị). **Thêm hay sửa câu tiếng Việt thì thêm vào `en.js`**; nội dung tài liệu, tin nhắn để `translate="no"`. Kiểm: `make test-web` (english.test), `prefs_check.py`, `settings_check.py` (cài đặt của app: `frontend/settings.js`; API riêng của người dùng: `proxy/own.js`).
- Chat proxy (`proxy/`, `functions/api/`, `wrangler.toml`): `make test-proxy` · `make test-leak`, không cần key thật; cài đặt và giới hạn ở docs/deploy.md mục Chat proxy. Đăng nhập: `proxy/auth.js` ↔ `backend/app/auth.py`, tài khoản ở `proxy/accounts.json` (docs/deploy.md mục Sign-in), `login_check.py`. `?assistant=echo` = AI giả lập (ui_smoke dùng).
- Server 8000 và Qwen trong Chrome không cùng vừa 12 GB VRAM: tắt một bên trước khi chạy bên kia.
- Tắt server: `make stop` (đừng `pkill -f` khi pattern nằm trong cùng lệnh shell). `make dev`/`serve` từ chối chạy khi cổng đã có server (uvicorn load model trước khi bind cổng → tranh VRAM rồi treo, Ctrl+C không thoát).

## Luật cứng
Chỉ phần chat được gọi AI đám mây, qua proxy Cloudflare, và chỉ gửi bản đã ẩn danh. Mọi bước nhận diện dữ liệu nhạy cảm vẫn chạy trên máy người dùng. Proxy không bao giờ nhận dữ liệu thô.
Fail closed; giá trị thật không rời gateway, không vào log; server tự mask mọi tin nhắn đi ra.
