# Step 6: Nhiều định dạng file, thanh tiến trình, và Qwen nhỏ gọn chạy trong trình duyệt

Ba việc: (1) đưa vào và xuất ra nhiều định dạng, (2) có tiến trình khi xử lý file và hết giật, (3) Qwen tải nhanh.

## 1. Định dạng file

- **Đọc:** `backend/app/docs.py` và bản port `frontend/local/docs.js` (không thêm thư viện: zip + XML tự đọc, trình duyệt dùng
  `DecompressionStream`). `docs.test.mjs` so khớp tuyệt đối JS với Python trên mọi fixture (`backend/fixtures/make_office.py`).
- **Fail closed:** zip bomb, XML có DTD, file khai gian kích thước, mật khẩu, đời cũ, chỉ có ảnh, không phải UTF-8 đều bị chặn.
  Khoảng trắng lạ (nbsp…) và ký tự vô hình bị chuẩn hóa, vì chúng giấu được giá trị khỏi rule.
- **Xuất:** `frontend/local/export.js`, dựng từ bản đã che. Word giữ định dạng bằng cách thay từng đoạn chữ trong XML gốc, chỉ chép phần
  chữ và kiểu; đọc lại và so với bản đã che, không chứng minh được thì tạo file mới. PDF tự dựng, nhúng Be Vietnam Pro.

## 2. Tiến trình và độ mượt

| Nguyên nhân giật/chậm | Sửa |
|---|---|
| Quét nhanh xếp hàng sau Qwen đang tải/đang chạy (chung 1 worker): upload xong không thấy gì | Mỗi model một worker |
| Mỗi gói mạng khi tải model vẽ lại toàn bộ trạng thái (163 lần trong 1,8 s) | Tối đa 5 lần/giây, chỉ đụng DOM khi nội dung đổi |
| Câu trả lời vẽ lại cả markdown theo từng mảnh nhỏ | Gộp theo khung hình |
| Hiệu ứng chạy bằng `background-position`, `box-shadow` | Chỉ `transform`/`opacity` |
| Mỗi lần mở trang hỏi mạng từng file | Service worker giữ trọn một bản build (`BUILD` = hash, `make web` tự điền), bản mới tự thay |
| pdf.js chặn khởi động trang | Nạp khi cần |
| NER trên CPU chạy 1 luồng | COOP/COEP → 4 luồng: 9.000 ký tự 12,4 s → 3,9 s |
| `merge`/`propagate` bậc hai: hợp đồng 130 KB, 3.200 mục không bao giờ xong | Cùng kết quả (kiểm 28.000 ca ngẫu nhiên, cả Python lẫn JS), 0,9 s |

Thanh tiến trình: đọc trang x/y → NER đoạn x/y → hộp kiểm tra, có nút Hủy; quét sâu hiện %.
Lúc quét sâu trên GPU: 2/520 khung hình quá 34 ms.

## 3. Qwen: 3,7 GB → 359 MB

Đường truyền đo được ~10 MB/s dù 1 hay 6 kết nối → tải song song vô ích, phải **giảm dung lượng**. Qwen3-0.6B gốc không bắt được bệnh án
(PERF_REPORT E5b), nên fine-tune riêng cho việc này trên RTX 3060 (`backend/distill/`):

1. `gen.py`: Qwen3-4B (llama.cpp, 20 chuỗi song song) viết 2.999 văn bản giả phải chép nguyên văn các giá trị giả cho trước → nhãn chính xác,
   cộng thêm mục mà Qwen3-4B và NER cùng thấy.
2. `forms.py`: biểu mẫu, bảng, CSV, tin nhắn, văn bản không có PII (nhãn chính xác, không cần LLM).
3. `train.py`: LoRA r=64 rồi gộp. Hai lượt (2 epoch trên nửa dữ liệu, 3 epoch trên toàn bộ), `average.py` lấy trung bình trọng số: tốt hơn từng lượt.
4. `quant.py` + `export_onnx.py`: 4-bit, embedding và LM head dùng chung một ma trận. Tự lượng tử hóa vì RTN của builder làm rơi nhiều mục;
   builder 0.11.4 + transformers 5 còn ghi sai `rope_theta` (10.000 thay vì 1.000.000), script ghi lại bảng đúng.

| | Qwen3-4B Q8 (server) | Qwen3-0.6B float | **Qwen3-0.6B 4-bit trong Chrome** |
|---|---|---|---|
| `evalset.DOCS` (23 văn bản, 142 vị trí): recall / precision | 0,810 / 0,824 | 0,965 / 0,825 | **0,965 / 0,812** |
| … Bệnh án · Thu nhập | 0,64 · 0,33 | 0,89 · 0,94 | **0,89 · 0,94** |
| `evalset.TEST` (10 văn bản, 51 vị trí, viết sau bản thử đầu, không dùng để train hay chọn model): recall / precision | 0,941 / 0,870 | 0,961 / 0,845 | **0,941 / 0,842** |
| Fixture + hold-out (5 file): recall / precision | 1,00 / 0,942 | 1,00 / 0,909 | **1,00 / 0,909** |

| Trong Chrome, RTX 3060 | Qwen3-4B (trước) | Qwen3-0.6B (sau) |
|---|---|---|
| Tải (q4 / q4f16) | 3.779 / 2.756 MB | **359 / 323 MB** (+ 11 MB tokenizer) |
| Thời gian tải ở 10 MB/s | ~6 phút | **~37 s** |
| Nạp lại từ máy · mở lại trang có đủ 2 model | 6,8 s · 8,6 s | **1,7 s · 3,0 s** |
| Quét sâu hợp đồng 2 trang · hồ sơ 1 trang | 28 s · 12 s | **6,6 s · 1,8 s** |
| Lần đầu thật qua Internet (profile trắng): có kết quả quét sâu | 414 s | **91 s** |
| VRAM · RAM (tổng RSS) | 6,8 · 9,9 GB | **1,3 · 6,9 GB** |

- Model do chính site phục vụ (mảnh < 25 MiB): CSP không còn cho gọi Hugging Face. 4 mảnh song song, mảnh lỗi tải lại một mình.
  Bắt đầu tải ngay khi mở trang app (trừ mạng tiết kiệm dữ liệu/di động). File Qwen3-4B cũ trong máy người dùng tự bị xoá.
- Khi nạp, model phải tự trả lời đúng một câu kiểm tra; sai thì không được coi là "quét sâu". Máy có `shader-f16` chạy sai thì lùi về q4.
- `?assistant=local` của bản trình duyệt bỏ: model này chỉ biết trích PII, không chat.

**Giới hạn (đọc trước khi tin số liệu)**
- Hai bộ eval do cùng người viết bộ sinh dữ liệu soạn ra, cỡ nhỏ; `DOCS` đã được nhìn khi chỉnh bộ sinh. `TEST` khách quan hơn: ở đó
  bản 4-bit **bằng** Qwen3-4B về recall, precision thấp hơn 0,03 (che thừa, người dùng bỏ che được).
- Biến thể q4f16 chưa chạy được trên máy này (Chrome Linux/NVIDIA không có `shader-f16`): mới kiểm bằng ONNX Runtime CPU, cộng câu tự kiểm tra khi nạp.
- LLM trên CPU (WASM) chạy được nhưng ~15 s cho một câu → không bật; không có WebGPU vẫn là NER + rules.

## Làm lại model

```bash
.venv/bin/pip install --no-deps -r backend/requirements-distill.txt
cd backend && ../.venv/bin/python distill/gen.py 3000 && cd ..      # ~2 giờ, cần `make setup-gguf`, dữ liệu vào data/distill/
.venv/bin/python backend/distill/train.py --epochs 2 --forms 5000 --out data/distill/pilot   # ~45 phút (lần đầu: mới có 1.467 văn bản)
.venv/bin/python backend/distill/train.py --epochs 3 --out data/distill/student        # ~90 phút
.venv/bin/python backend/distill/average.py data/distill/pilot data/distill/student data/distill/soup
.venv/bin/python backend/distill/evaluate.py data/distill/soup -v   # so với: evaluate.py 4b
.venv/bin/python backend/distill/export_onnx.py data/distill/soup   # → frontend/models/VeilGuard (đổi NAME khi train lại)
DISPLAY=:1 .venv/bin/python backend/distill/eval_web.py -v          # trong Chrome thật, cần make web-serve
```

Trọng số không vào git: `data/distill/soup` (gốc) và `frontend/models/VeilGuard` (ONNX). Mất cả hai thì chép lại từ bản đã deploy.
