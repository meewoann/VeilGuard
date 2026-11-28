# VeilGuard

Gateway chặn file PDF trước khi chúng tới các nền tảng AI. **AI chạy ngay trên máy** tự tìm dữ liệu nhạy cảm, thay bằng mã (`Nguyễn Văn Anh → [Customer_1]`, `001090012345 → [IdentityNumber_1]`), rồi chỉ gửi bản ẩn danh. Người dùng vẫn nhờ AI giải quyết được việc, còn dữ liệu thật không rời khỏi máy.

Repo kèm một giao diện chat mô phỏng để demo. "AI" nhận tin nhắn trong demo là **AI giả lập**: không có dịch vụ AI thật nào được gọi.

## Chạy

Cần Linux, Python 3.10, GPU NVIDIA khoảng 9 GB VRAM. Không có GPU vẫn chạy được, nhưng chỉ còn lớp rules.

```bash
make setup      # tạo .venv + cài thư viện (torch CUDA 13)
make setup-gguf # tùy chọn: backend llama.cpp cho deep scan ~2,8 s (không có thì tự dùng hf-fast ~4 s)
make models     # tải model một lần: NER tiếng Việt + Qwen3-4B (fp16 + GGUF Q8)
make dev        # http://127.0.0.1:8000
make serve      # cho người khác trong mạng truy cập: http://<IP máy>:8000
```

Cấu hình qua biến môi trường, xem `.env.example`. Đáng chú ý:
- `VEILGUARD_LLM_PROFILE=fast|hf-fast|baseline`: tốc độ lớp LLM (2,8 s / 4 s / 17 s cho 2 trang, recall như nhau). Xem `PERF_REPORT.md`.
- `VEILGUARD_ASSISTANT=local`: AI giả lập dùng chính Qwen trên máy để trả lời thật trên bản ẩn danh.
- `VEILGUARD_MODELS=off`: chạy không cần GPU (chỉ lớp rules).
- `VEILGUARD_CORS_ORIGINS`: dùng khi host `frontend/` ở chỗ khác. Lúc đó sửa thẻ `<meta name="veilguard-api">` trong `index.html`.

## Kịch bản demo 3 phút

File mẫu (dữ liệu giả) nằm ở `backend/fixtures/`. Chạy `make fixtures` nếu chưa có.

1. **Chặn và tự nhận diện.** Kéo `hop_dong_tin_dung.pdf` vào khung chat. File bị chặn lại, cửa sổ kiểm tra mở ra ngay. Tên và CCCD đã được tô màu, kèm biểu tượng lớp đã phát hiện ra chúng: 🤖 NER · 📏 rule · 🔁 lan truyền. Vài giây sau, 🧠 LLM phân tích xong ngữ cảnh và **bệnh án, thu nhập** sáng lên. Đây là những thứ regex không bao giờ bắt được.
2. **Vì sao cần AI.** Bấm tắt nút 🧠 LLM. Bệnh án và thu nhập chuyển sang đỏ, gắn nhãn **LỌT**, và cột "Bản AI sẽ nhận" hiện nguyên văn: đây là thứ sẽ bị gửi đi nếu không có lớp AI. Nút gửi bị khóa cho tới khi bật lại.
3. **Người dùng vẫn kiểm soát.** Bấm vào một mục để bỏ che, hoặc bôi đen một đoạn để che thêm. Cột bên phải luôn là đúng văn bản AI sẽ nhận.
4. **Vẫn nhờ AI được.** Bấm *Gửi bản đã ẩn danh*, rồi hỏi: "Tóm tắt hợp đồng, bên vay có rủi ro sức khỏe gì không?". AI chỉ thấy `[Customer_1]`, `[Health_1]`… Bấm 👁 để đổi các mã về giá trị thật, ngay trên máy bạn.
5. **Kiểm chứng.** Mở 🔍 *Payload gửi đi*: đúng JSON đã gửi ra ngoài, kèm kết quả đối chiếu "không có giá trị thật nào". Hỏi tiếp bằng tên thật, ví dụ "Nguyễn Văn Anh bị viêm gan B thì sao?": server vẫn tự che. Thử thêm `scan_gia_lap.pdf`: file bị chặn vì không đọc được nội dung.

## Kiến trúc

```
PDF ─▶ trích text ─┬─▶ 🤖 NER tiếng Việt (tên, địa chỉ)         ~0,1 s  ┐
                   ├─▶ 🧠 LLM Qwen3-4B (ngữ cảnh: bệnh án,        ~2,8 s  ├─▶ kiểm chứng ─▶ gộp ─▶ lan truyền ─▶ [Label_N]
                   │      thu nhập, người thứ 2/3…)                       │   (chống bịa)         ("anh Anh")      │
                   └─▶ 📏 Rules (CCCD, SĐT, email, STK, MST)      <1 ms   ┘                                        ▼
                                          chốt chặn cuối: payload còn giá trị thật nào không? ─▶ AI giả lập (echo | local)
```

- `backend/app/`: `pdf` (trích text, fail closed) · `ai_ner`, `ai_llm`, `rules` (3 lớp phát hiện) · `pii` (gộp, lan truyền) · `mask` (vault `[Label_N]`, khôi phục, chốt chặn) · `assistant` (AI giả lập) · `main` (API).
- `frontend/`: HTML/CSS/JS thuần, không cần build. Backend serve luôn, hoặc host riêng.
- API: `POST /api/scan?mode=fast|deep` · `POST /api/preview` · `POST /api/chat` (stream NDJSON) · `GET /api/config`.

## Kết quả đo (3 tài liệu mẫu, `backend/scripts/eval_layers.py`)

```
layers                 recall  prec   giây   Customer  Health  Income
rules                    0.67  1.00    0.0      0.40    0.00    0.00
fast: rules+ner+prop     0.87  0.96    0.1      1.00    0.00    0.00
llm                      0.93  1.00   22.3      0.80    1.00    1.00
deep: all + prop         1.00  0.97   22.5      1.00    1.00    1.00
```

Không lớp nào đủ một mình: riêng LLM vẫn sót tên mà NER bắt được, riêng NER không thấy bệnh án. Bộ mẫu chỉ có 3 tài liệu, nên đây là kiểm chứng tính đúng, chưa phải số liệu thống kê.

## Bảo đảm an toàn

- Không gọi AI đám mây ở đâu cả. Model chạy offline (`HF_HUB_OFFLINE=1`).
- **Fail closed:** PDF scan, PDF có mật khẩu, file hỏng, hoặc lỗi khi nhận diện → chặn file. LLM quá giờ → trả kết quả `fast` kèm cảnh báo, không bao giờ khai là `deep`.
- Server tự che cả câu gõ tay, không tin client. Trước khi "gửi ra ngoài" còn một **chốt chặn** dò lại payload; nếu còn giá trị thật thì chặn tin nhắn (HTTP 422).
- `logs/audit.jsonl` chỉ ghi nhãn, số lượng, lớp phát hiện và thời gian, không ghi giá trị.
- Test: `make test` (75 test, có leak test cho mọi nhãn, cần GPU) · `make test-fast` (không cần GPU) · `backend/scripts/ui_smoke.py` (Chrome chạy hết kịch bản demo).

## Giới hạn hiện tại

- Chưa có OCR: PDF scan bị chặn chứ chưa đọc được.
- Deep scan khoảng 2,8 giây cho mỗi 2 trang (profile `fast`). GPU chỉ xử lý một yêu cầu tại một thời điểm, nhiều người dùng cùng lúc sẽ phải xếp hàng.
- Vault và lịch sử chat nằm trong RAM của một process: mất khi khởi động lại, chưa có TTL hay đăng nhập.
- Lịch sử chat phía trình duyệt (kể cả bản có dữ liệu thật để bật 👁) lưu trong `localStorage` của chính máy người dùng.
- Chưa có Dockerfile hay HTTPS. Xem phần "Deploy" trong `docs/README.md`.
