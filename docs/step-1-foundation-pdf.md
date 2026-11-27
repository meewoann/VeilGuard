# Step 1: Khung dự án, PDF, sẵn sàng model AI

**Mục tiêu:** Server FastAPI chạy được, bộ PDF test giả tiếng Việt kèm đáp án, endpoint nhận PDF → text theo trang (chặn đúng file không kiểm tra được), và cả hai model AI load + chạy được trên GPU ở chế độ offline.

**Skills dùng:** `veilguard-daily-step`, `pdf-text-extraction`, `local-ai-models`

## Checklist

### Khung dự án
- [x] `git init`, `.gitignore` (`__pycache__/`, `logs/`, `.env`, `*.pyc`, `.pytest_cache/`)
- [x] `requirements.txt`: `fastapi`, `uvicorn[standard]`, `python-multipart`, `pymupdf`, `reportlab`, `transformers`, `pillow>=10`, `pytest>=8`, `httpx`, `torch==2.14.0` (index cu130)
- [x] Cài vào `.venv` (xem `CLAUDE.md`; máy thiếu ensurepip nên tạo venv `--without-pip` rồi khởi tạo pip từ wheel)
- [x] `backend/app/main.py`: FastAPI, `GET /api/health`, mount `frontend/` (placeholder `index.html`)
- [x] `pytest.ini`: đăng ký marker `gpu`

### Fixture PDF (dữ liệu GIẢ) + đáp án
- [x] `backend/fixtures/make_fixtures.py` sinh:
  - `hop_dong_tin_dung.pdf`: ≥ 2 trang; bên vay tên VIẾT HOA, bên bảo lãnh họ hiếm; tên gọi tắt "anh X"; CCCD, SĐT, email, STK, địa chỉ nhiều cấp; **bệnh án + thu nhập** (thứ chỉ LLM bắt được)
  - `ho_so_nhan_su.pdf`: họ tên, ngày sinh, CCCD, email, MST, địa chỉ, lương, tình trạng sức khỏe
  - `bao_cao_khong_nhay_cam.pdf`: không có PII cá nhân; có bẫy: "Hà Nội", "đường Lê Lợi", "Bệnh viện Bạch Mai", tên công ty, số hóa đơn, số tiền doanh thu
  - `scan_gia_lap.pdf` (chỉ có hình) và `protected.pdf` (mật khẩu: `doc.save(..., encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")`)
  - Lấy văn bản benchmark trong `.claude/skills/local-ai-models/SKILL.md` làm mẫu
- [x] `backend/fixtures/expected.json`: `{file: [{label, text}]}`, nguồn sự thật cho đánh giá ở step 2–3

### Trích xuất PDF
- [x] `backend/app/pdf.py`: `extract_text(bytes) -> list[str]` + `PdfError` (NFC normalize; chặn mật khẩu / scan / quá dài / hỏng)
- [x] `POST /api/scan` (tạm chỉ trích xuất): kiểm tra `%PDF-`, giới hạn 20 MB, trả `{blocked:false, pages}` hoặc `{blocked:true, reason}`

### Sẵn sàng model AI
- [x] `backend/scripts/download_models.py`: tải 2 model (bỏ qua nếu đã có cache), in dung lượng
- [x] `backend/app/ai_ner.py`, `backend/app/ai_llm.py`: chỉ phần **load + một hàm gọi thô** theo snippet trong `local-ai-models` (logic gộp/kiểm chứng để step 2–3)
- [x] Load model một lần trong FastAPI lifespan + warm-up; `GET /api/config` → `{gpu, ner: ready, llm: ready|unavailable}`
- [x] Chạy với `HF_HUB_OFFLINE=1` → vẫn load được (chứng minh không gọi mạng lúc chạy)

### Test
- [x] `backend/tests/test_pdf.py`: dấu tiếng Việt khớp; scan / mật khẩu / file rác → `PdfError`
- [x] `backend/tests/test_api.py`: `/api/health`; `/api/scan` với PDF hợp lệ, `.txt` đổi đuôi, file scan
- [x] `backend/tests/test_models.py` (`@pytest.mark.gpu`): NER trả `PERSON` cho "NGUYỄN VĂN ANH"; LLM trả JSON parse được

## Definition of Done

```bash
make fixtures
make test                                  # tất cả xanh (kể cả gpu)
make dev &
curl -s localhost:8000/api/config                     # gpu: true, ner: ready, llm: ready
curl -s -F file=@backend/fixtures/hop_dong_tin_dung.pdf localhost:8000/api/scan | head -c 300
curl -s -F file=@backend/fixtures/scan_gia_lap.pdf localhost:8000/api/scan   # blocked: true
nvidia-smi --query-gpu=memory.used --format=csv       # ~8–9 GB khi đã load
```

## Rủi ro / ghi chú
- Ban đầu cài bằng `pip3 install --user` và gặp lỗi do Pillow/brotli/pytest của hệ thống quá cũ. Đã chuyển sang `.venv` cách ly, cách tạo venv ghi trong `CLAUDE.md`.
- VRAM ~8,2GB cho cả 2 model, còn dư trên card 12GB. Nếu app khác đang chiếm GPU thì `llm: unavailable` → app vẫn chạy ở chế độ `fast`.
