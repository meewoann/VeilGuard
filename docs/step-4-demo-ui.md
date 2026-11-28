# Step 4: UI chat mô phỏng + demo end-to-end

**Mục tiêu:** Giao diện chat kiểu ChatGPT/Claude (thương hiệu riêng "VeilGuard Chat") để demo trọn tính năng: upload PDF → bị chặn → review (thấy rõ **lớp AI nào** phát hiện cái gì) → gửi bản ẩn danh → AI giả lập trả lời → bật xem dữ liệu thật. Không có chat với AI thật.

**Skills dùng:** `veilguard-daily-step`, `chat-ui-simulator`, `pseudonymization`

## Checklist

### Layout (`frontend/index.html`, `style.css`)
- [x] Sidebar: "+ New chat", danh sách hội thoại (localStorage), badge `deep: NER + Qwen3-4B + rules` / `fast`, GPU
- [x] Cột tin nhắn giữa, bubble user phải / AI trái, composer dính đáy (📎, kéo-thả, Enter gửi)
- [x] Light/dark, màn hình hẹp dùng được

### Luồng chặn + review (`frontend/app.js`)
- [x] Chọn PDF → `/api/scan?mode=fast` → mở review modal ngay; song song gọi `mode=deep`, có thanh "🧠 AI đang phân tích ngữ cảnh…", kết quả mới nháy sáng khi về
- [x] `blocked` → modal đỏ + lý do
- [x] Review modal: text gốc tô màu theo nhãn; badge nguồn 🤖 NER · 🧠 LLM · 📏 rule · 🔁 lan truyền (+ score khi hover); thanh lọc bật/tắt từng lớp; click để bỏ che; bôi đen → "Ẩn thêm"; preview bản AI sẽ thấy; chip đếm theo nhãn; "Gửi bản đã ẩn danh" / "Hủy"
- [x] Escape HTML mọi chuỗi từ server/AI

### Chat với AI giả lập
- [x] `backend/app/assistant.py`: chế độ `echo` (mặc định, trích lại payload đã nhận) và `local` (dùng Qwen đã load để trả lời thật trên bản ẩn danh)
- [x] `POST /api/chat` → NDJSON stream (`delta` … `done` với `masked`, `display`, `payload`); server mask cả câu gõ tay
- [x] Tin nhắn AI: token thành pill màu + toggle "👁 Hiện dữ liệu thật"

### Payload inspector
- [x] Panel phải: JSON chính xác đã "gửi ra ngoài" ở lượt cuối; cảnh báo đỏ nếu thấy giá trị thật

### E2E + hoàn thiện
- [x] `backend/tests/test_e2e.py`: scan (deep) → chat 2 lượt (lượt 2 gõ tên thật + hỏi về bệnh án) → payload cả 2 lượt sạch, `display` có giá trị thật
- [x] Log (`logs/audit.jsonl`: thời gian, số entity theo nhãn + nguồn, mode, thời gian scan), test quét log không chứa giá trị thật
- [x] `README.md` gốc: cài đặt, chạy, **kịch bản demo 3 phút**, bảng benchmark các lớp AI, giới hạn (OCR, tốc độ deep scan, vault in-memory)

## Definition of Done

```bash
make test
make dev        # hoặc: make serve (người khác trong mạng truy cập)
# Mở http://localhost:8000, chạy kịch bản demo:
# 1. Upload hop_dong_tin_dung.pdf → tên/CCCD hiện ngay (🤖📏), vài giây sau bệnh án/thu nhập hiện thêm (🧠)
# 2. Tắt lớp 🧠 trên thanh lọc → thấy bệnh án/thu nhập sẽ bị lọt nếu chỉ dùng rule/NER
# 3. Gửi "Tóm tắt hợp đồng, bên vay có rủi ro sức khỏe gì không?" → AI trả lời với [Customer_1], [Health_1]; bật 👁
# 4. Payload inspector sạch; upload scan_gia_lap.pdf → bị chặn
```

## Rủi ro / ghi chú
- Từ step 3: deep scan ~17s cho hợp đồng 2 trang. UI bắt buộc gọi `mode=fast` (~0,1s) để mở modal ngay, rồi `mode=deep` và trộn kết quả (so khớp theo `id`, entity mới của 🧠 nháy sáng). Request deep giữ GPU lock nên request fast của người khác sẽ phải chờ: chấp nhận cho demo.
- Từ step 3: response có `warnings` (LLM lỗi/quá giờ → `mode: "fast"`) và `entities[].uncertain` (AI không đồng thuận). UI hiện ❓ "AI nghi đây là địa chỉ công cộng", vẫn che theo mặc định.
- Từ step 2: `/api/chat` phải mask câu gõ tay bằng `pii.detect` + `vault.known_entities()` rồi `pii.merge`, áp `apply_overrides` cho attachment, và lúc đó mới gọi `vault.mask` thật (scan chỉ preview trên bản sao vault).
- `/api/scan` đã trả `entities[].id/source/sources/score/page`, `page_starts`, `conversation_id`, `attachment_id`: UI dùng trực tiếp.
- Highlight theo offset: ký tự tiếng Việt NFC đều nằm trong BMP nên offset Python ↔ JS khớp. Nếu có emoji thì phải chuyển đổi.
- Giữ 3 file tĩnh, không framework. `app.js` > ~600 dòng thì tách `review.js`.

## Kết quả (2026-11-28)

- `backend/scripts/ui_smoke.py` cho Chrome headless chạy đúng kịch bản demo ở trên (4 bước + kiểm tra mỗi người đúng 1 token), không có lỗi JS. Ảnh chụp trong `logs/ui/`.
- Thêm ngoài kế hoạch: `/api/preview` (bản xem trước chính xác theo lựa chọn của người dùng), chốt chặn cuối trong `/api/chat` (payload còn giá trị thật → 422), nút gửi bị khóa khi đang mô phỏng tắt một lớp.
- Lỗi phát hiện nhờ ảnh chụp UI: LLM giữ danh xưng ("bà Khổng…") nên cùng một người ra 3 token. Đã sửa ở `pii.strip_title` và có test.
- Chế độ `VEILGUARD_ASSISTANT=local`: Qwen trả lời trên bản ẩn danh ("Nhân viên đang điều trị [Health_1], hạn chế làm thêm giờ"), bật 👁 thì hiện lại giá trị thật.
