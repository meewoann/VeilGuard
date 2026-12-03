# VeilGuard: Dùng AI chặn rò rỉ dữ liệu nhạy cảm khi upload PDF lên AI

## Bài toán

Nhân viên hay upload PDF (hợp đồng, hồ sơ khách hàng, hồ sơ nhân sự…) lên ChatGPT/Claude để nhờ tóm tắt, soát lỗi, trả lời câu hỏi. Dữ liệu nhạy cảm trong đó (họ tên, CCCD, SĐT, STK, bệnh án, thu nhập…) bị gửi ra ngoài.

**VeilGuard** là một gateway đứng giữa người dùng và AI:

1. **Chặn** file PDF trước khi nó tới AI.
2. **AI chạy ngay trên máy tự nhận diện** thông tin nhạy cảm, kể cả loại cần hiểu ngữ cảnh ("anh Anh" chính là bên vay, "viêm gan B" là bệnh án).
3. **Ẩn danh hóa**: `Nguyễn Văn Anh → [Customer_1]`, `001090012345 → [IdentityNumber_1]`.
4. Chỉ gửi **bản đã ẩn danh** cho AI bên ngoài (bản web: AI thật qua proxy; bản server Python: AI giả lập).
5. **Khôi phục** giá trị thật trong câu trả lời, chỉ hiển thị cho người dùng.

## Hai cách chạy (step 5)

- **Trình duyệt (mặc định, bản public):** site tĩnh trên Cloudflare Pages. PDF được đọc, quét bằng AI và che ngay trên máy
  người dùng (pdf.js + Transformers.js, WebGPU hoặc WASM, trong Web Worker). Không có backend nhận tài liệu. Chi tiết, số đo
  và quyết định: [step-5-client-side.md](step-5-client-side.md).
- **Server Python (`?api=server`):** backend FastAPI bên dưới, giữ lại để phát triển, benchmark và làm baseline.

## Kiến trúc: AI làm lõi, rule làm lưới an toàn

```
                         Gateway (FastAPI, chạy hoàn toàn trên máy, GPU RTX 3060)
PDF ─▶ trích text ─┬─▶ 🤖 NER transformer (tên người, địa chỉ)        ~50 ms  ┐
                   ├─▶ 🧠 LLM local Qwen3-4B (ngữ cảnh: bệnh án,      ~5 s    ├─▶ kiểm chứng ─▶ gộp ─▶ lan truyền ─▶ mask ─▶ AI giả lập
                   │      thu nhập, tên gọi tắt, địa chỉ cá nhân?)            │   (chống bịa)          ("anh Anh")   [Label_N]  (echo / local)
                   └─▶ 📏 Rules (CCCD, SĐT, email, STK, MST)          <1 ms   ┘
```

### Vì sao cần ghép cả ba lớp: benchmark ngày 2026-11-28

Văn bản test: hợp đồng tín dụng giả, có 11 mục nhạy cảm (tên VIẾT HOA, họ hiếm "Khổng", tên gọi tắt "Anh Anh", bệnh án, thu nhập, CCCD, địa chỉ…).

| Cách | Bắt được | Bỏ sót |
|---|---|---|
| Chỉ regex + rule | 6/11 | **cả 3 tên** (VIẾT HOA, họ hiếm, gọi tắt), bệnh án, thu nhập |
| 🤖 NER (`NlpHUST/ner-vietnamese-electra-base`) | cả 2 tên (kể cả VIẾT HOA, họ "Khổng"), địa chỉ | mọi loại số, bệnh án, thu nhập |
| 🧠 LLM (`Qwen3-4B-Instruct-2507`, 5,1s, 7,7GB VRAM) | 8/11, **là lớp duy nhất bắt được bệnh án + thu nhập** | **bỏ sót tên "Khổng Thị Lan Hương"**, địa chỉ |
| NER + rules | 8/11 | tên gọi tắt, bệnh án, thu nhập |
| **NER + LLM + rules + lan truyền** | **11/11** | |

Không lớp nào đủ một mình. Lớp "lan truyền" tự che "anh Anh" sau khi đã biết "NGUYỄN VĂN ANH".

### Đánh giá chính thức trên 3 fixture (step 3, `backend/scripts/eval_layers.py`)

```
layers                 recall  prec   giây   Customer  Health  Income
rules                    0.67  1.00    0.0      0.40    0.00    0.00
ner                      0.37  0.92    0.1      0.90    0.00    0.00
fast: rules+ner+prop     0.87  0.96    0.1      1.00    0.00    0.00
llm                      0.93  1.00   22.3      0.80    1.00    1.00
deep: all + prop         1.00  0.97   22.5      1.00    1.00    1.00
```
Deep scan: hợp đồng 2 trang (3.700 ký tự) 16,9s, hồ sơ 1 trang 5,3s. False positive duy nhất ("số 1 Lê Lợi, TP Huế", địa chỉ cửa hàng) được gắn cờ `uncertain` vì LLM không xác nhận. Bộ fixture nhỏ (3 tài liệu) nên đây là kiểm chứng, chưa phải số liệu thống kê.

**Nguyên tắc bất biến**
- Chỉ phần chat được gọi AI đám mây, qua proxy Cloudflare, và chỉ gửi bản đã ẩn danh. Mọi bước nhận diện chạy trên máy người dùng. Proxy không bao giờ nhận dữ liệu thô (xem README, mục Chat proxy).
- Fail closed: lỗi đọc file / PDF scan / có mật khẩu → chặn. LLM không chạy được → báo rõ là scan `fast`.
- Giá trị thật không rời gateway, không vào log.
- Server luôn tự mask mọi tin nhắn đi ra, không tin client.

## Cấu trúc thư mục

```
backend/                     FastAPI: API + serve frontend
  app/        main.py · config.py · pdf.py · rules.py · ai_ner.py · ai_llm.py · pii.py (điều phối) · mask.py · assistant.py
  tests/      conftest.py (tự sinh fixture) · test_*.py
  fixtures/   make_fixtures.py → *.pdf + expected.json (dữ liệu GIẢ, không commit)
  scripts/    download_models.py · eval_layers.py
  requirements-dev/gguf/distill.txt (tùy chọn) · pytest.ini
requirements.txt             thư viện Python của backend (make setup cài)
frontend/     index.html · app.js · style.css (HTML/JS thuần, không build) · _headers (CSP cho Pages)
  local/      gateway.js (port main.py) · worker.js (model, Web Worker) · pipeline.js (port rules/pii/mask) · ner.js · pdf.js
  tests/      *.test.mjs: pipeline JS == Python, NER ONNX == PyTorch, pdf.js == PyMuPDF (make test-web)
  models/     NER ONNX cắt <25 MiB (sinh bởi export_ner_onnx.py, không commit)
Makefile · .env.example · CLAUDE.md · package.json (chỉ tool dev: test Node, wrangler)
```

## Deploy cho người khác truy cập

- **Public (step 5):** **https://veilguard.pages.dev** · `make deploy` → Cloudflare Pages (miễn phí, `*.pages.dev`, HTTPS). Người dùng chỉ mở URL; AI chạy trên
  máy họ, máy mình tắt web vẫn chạy. Cần `npx wrangler login` một lần.

- **Trong mạng LAN:** `make serve` mở cổng 8000 trên `0.0.0.0`, người khác vào `http://<IP máy>:8000` (đã thử qua IP LAN).
- **Cấu hình chỉ qua biến môi trường** (`.env.example`): tắt model, giới hạn upload, CORS khi FE host riêng, chạy chỉ API (`VEILGUARD_FRONTEND_DIR=` để trống).
- **FE tách được:** `frontend/` là file tĩnh, host ở nginx/CDN nào cũng được, chỉ cần trỏ API + đặt `VEILGUARD_CORS_ORIGINS`.
- **Chưa làm (khi cần):** Dockerfile + compose có GPU (máy chưa có Docker nên chưa test được), HTTPS/reverse proxy, đăng nhập. Hiện vault nằm trong RAM, chạy 1 process vì GPU dùng chung.

## Stack

Python 3.10 (`.venv`) · FastAPI · PyMuPDF · transformers · torch 2.14 cu130 · HTML/CSS/JS thuần. Model (đã tải sẵn vào `~/.cache/huggingface`): `NlpHUST/ner-vietnamese-electra-base` (~0,5GB), `Qwen/Qwen3-4B-Instruct-2507` (~8GB).

## Lộ trình 4 bước (mỗi ngày 1 bước)

| Bước | File | Kết quả cuối ngày |
|---|---|---|
| 1 | [step-1-foundation-pdf.md](step-1-foundation-pdf.md) | Khung dự án, PDF test giả + đáp án, trích xuất PDF, model AI load được trên GPU |
| 2 | [step-2-ai-ner-core.md](step-2-ai-ner-core.md) | Pipeline nhận diện: NER + rules + gộp + lan truyền, ẩn danh hóa/khôi phục, scan `fast` |
| 3 | [step-3-ai-llm-context.md](step-3-ai-llm-context.md) | Lớp LLM ngữ cảnh, chống bịa, scan `deep`, bảng so sánh từng lớp AI |
| 4 | [step-4-demo-ui.md](step-4-demo-ui.md) | UI chat mô phỏng: chặn → review (hiện lớp AI nào phát hiện) → gửi bản ẩn danh, AI giả lập, payload inspector |
| 5 | [step-5-client-side.md](step-5-client-side.md) | Toàn bộ AI chạy trên trình duyệt người dùng (WebGPU/WASM), deploy Cloudflare Pages |

## Tiến độ

| Bước | Trạng thái | Ngày | Ghi chú |
|---|---|---|---|
| 0. Lập kế hoạch + skills | ✅ | 2026-11-28 | Đổi sang hướng AI làm lõi sau benchmark 3 model. Bỏ chat thật. Model đã tải sẵn |
| 1 | ✅ | 2026-11-28 | 21 test xanh (gồm GPU), chạy trong `.venv` cách ly (torch 2.14 cu130). 2 model load offline trong ~4s, VRAM 8,05GB. Chưa commit git |
| 2 | ✅ | 2026-11-28 | Fast mode (rules+NER+lan truyền): recall 1,00 (tên: rules 0,40 → 1,00), precision 0,96, 64ms. 44 test xanh. Tái cấu trúc BE/FE + Makefile + git |
| 3 | ✅ | 2026-11-28 | Deep mode: recall 1,00 mọi nhãn (bệnh án/thu nhập 0 → 1,00), precision 0,97, 16,9s/hợp đồng. Prompt v5 tốt nhất trong 5 bản. 60 test xanh |
| 4 | ✅ | 2026-11-28 | UI chat + review + mô phỏng tắt lớp + payload inspector + AI giả lập echo/local. 74 test + UI smoke trên Chrome xanh. Sửa lỗi 1 người ra nhiều token (danh xưng) |
| 5 | ✅ | 2026-11-29 | Chạy trên trình duyệt: recall 1,00 mọi nhãn, precision 0,94 (bằng server); deep 28s/hợp đồng (server 2,4s); không GPU: NER WASM + rules. 3 chế độ E2E + kiểm tra mạng xanh, 78 test Python + 40 test JS |
| 6 | ✅ | 2026-12-01 | Word/Excel/PowerPoint/văn bản vào + xuất docx/pdf/xlsx/csv; thanh tiến trình, hết giật; Qwen3-0.6B fine-tune 359 MB thay Qwen3-4B 3,7 GB trong trình duyệt, deep 28 s → 6,6 s, recall ≥ 4B. [step-6](step-6-formats-progress-small-llm.md) |
| 7 | ✅ | 2026-12-01 | OCR ngay trên máy cho PDF scan và ảnh (Tesseract, model 531 KB, hai bên dùng chung); ký tự sai khoảng 1%, trang không đọc được bị bỏ và báo rõ; sửa lỗi pdf.js làm sập GPU, LLM tự nạp lại khi mất GPU. [step-7](step-7-ocr.md) |
| 8 | ✅ | 2026-12-03 | Model trình duyệt v2: thêm 2700 tài liệu (tiếng Anh, trộn Việt-Anh, triệu chứng, tâm thần/khuyết tật); CV tiếng Anh precision 0,87 → 1,00; chấm độc lập PhoNER_COVID19 trong Chrome: bệnh 0,61 → 0,72, tên 0,94 → 0,95. [step-8](step-8-english-phoner.md) |

## Việc tiếp theo (gợi ý)

- Tăng tốc deep scan (llama.cpp/vLLM, model lượng tử hóa) và hàng đợi khi nhiều người dùng.
- Extension trình duyệt chặn upload ngay trên web ChatGPT/Claude thật, gọi gateway này.
- Bộ dữ liệu đánh giá lớn hơn (nhiều loại văn bản) để có số liệu thống kê thật.
- Dockerfile + HTTPS + đăng nhập trước khi mở cho nhiều người dùng.

## Cách làm mỗi ngày

Mở Claude Code trong thư mục dự án và gõ: **`làm step N`** (hoặc "tiếp tục"). Skill `veilguard-daily-step` sẽ kiểm tra bước trước, làm checklist, chạy "Definition of Done" và cập nhật bảng tiến độ ở trên.

## Skills (`.claude/skills/`)

| Skill | Dùng cho |
|---|---|
| `veilguard-daily-step` | Quy trình làm 1 step/ngày + luật chung của dự án |
| `pdf-text-extraction` | Đọc PDF (PyMuPDF), chặn PDF scan/mật khẩu, sinh PDF test tiếng Việt |
| `local-ai-models` | Chạy NER + LLM trên GPU: snippet đã kiểm chứng, prompt, lỗi cài đặt của máy này, hiệu năng |
| `vn-pii-detection` | Pipeline AI-first: các lớp, nhãn, luật gộp, lan truyền, đánh giá; `patterns.py` = lớp rule |
| `pseudonymization` | Vault `[Label_N]`, mask/unmask, nhất quán theo hội thoại |
| `chat-ui-simulator` | UI chat, luồng chặn + review, AI giả lập, payload inspector |
