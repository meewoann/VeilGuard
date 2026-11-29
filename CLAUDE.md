# VeilGuard

Gateway dùng AI chạy trên máy để chặn PDF chứa dữ liệu nhạy cảm trước khi gửi lên AI: NER + LLM local (lõi) + rules (lưới an toàn) → thay bằng `[Label_N]` → gửi bản ẩn danh cho AI giả lập → khôi phục trong câu trả lời. Kèm UI chat mô phỏng để demo.

- Kế hoạch + tiến độ: `docs/README.md`. Mỗi ngày làm 1 step (`docs/step-N-*.md`) qua skill `veilguard-daily-step`.
- Trả lời người dùng bằng tiếng Việt.

## Git
- **Tuân theo `CONTRIBUTING.md`** (nhánh theo việc, không commit thẳng lên main = `master`, merge `--no-ff` khi test + eval xanh).
- **Chỉnh sửa gì cũng commit** (mỗi commit một thay đổi logic, prefix `feat:/fix:/test:/docs:/chore:/refactor:`, message tiếng Anh, test xanh trước khi commit).
- Repo **chỉ ở local**: không thêm remote, không push.
- File sinh ra không commit: `.venv/`, `.env`, `logs/`, PDF fixture + `expected.json` (test tự sinh lại).

## Cấu trúc
```
backend/    app/ (FastAPI: main, config, pdf, ai_ner, ai_llm, …) · tests/ · fixtures/ · scripts/ · requirements.txt
frontend/   index.html (+ app.js, style.css): HTML/JS thuần, backend serve hoặc host riêng
docs/       kế hoạch + tiến độ          .claude/skills/   skill của dự án
Makefile    setup · models · dev · serve · test · test-fast · fixtures
.env.example  mọi cấu hình qua biến môi trường (backend/app/config.py)
```

## Chạy
- **Luôn dùng `.venv`**, không cài gì bằng `pip3 install --user` (`~/.local` dùng chung với ROS). `make setup` tạo venv (máy thiếu ensurepip, không có sudo: pip được khởi tạo từ wheel).
- `make dev` (127.0.0.1:8000) · `make serve` (0.0.0.0, người khác trong mạng truy cập) · `make test` · `make test-fast` (không cần GPU).
- Tốc độ lớp LLM: `VEILGUARD_LLM_PROFILE=fast` (llama.cpp Q8, cần `make setup-gguf`, tự lùi về `hf-fast` nếu thiếu) · `hf-fast` · `baseline`. Đo: `make bench PROFILE=…` (tắt dev server trước). Kết quả và lý do trong `PERF_REPORT.md`.
- Model (cache ở `~/.cache/huggingface`): `NlpHUST/ner-vietnamese-electra-base`, `Qwen/Qwen3-4B-Instruct-2507` (fp16 + GGUF Q8 của bartowski). Makefile đặt sẵn `HF_HUB_OFFLINE=1`.
- UI: `.venv/bin/pip install -r backend/requirements-dev.txt` một lần, rồi `.venv/bin/python backend/scripts/ui_smoke.py` khi `make dev` đang chạy (Chrome headless chạy hết kịch bản demo). Tắt dev server trước `make test`: 2 bản model không vừa 12 GB VRAM.
- Tắt server: `make stop` (đừng `pkill -f` khi pattern nằm trong cùng lệnh shell). `make dev`/`serve` từ chối chạy khi cổng đã có server (uvicorn load model trước khi bind cổng → tranh VRAM rồi treo, Ctrl+C không thoát).

## Luật cứng
Không gọi AI đám mây ở đâu cả; fail closed; giá trị thật không rời gateway, không vào log; server tự mask mọi tin nhắn đi ra.
