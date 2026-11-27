# Step 2: Lõi nhận diện AI (NER) + ẩn danh hóa

**Mục tiêu:** Pipeline nhận diện chạy được ở chế độ `fast`: NER transformer là lõi, rules làm lưới an toàn, có gộp + lan truyền. Ẩn danh hóa `[Label_N]` nhất quán, khôi phục được, **có test chứng minh không lọt dữ liệu**.

**Skills dùng:** `veilguard-daily-step`, `vn-pii-detection`, `local-ai-models`, `pseudonymization`

## Checklist

### Các lớp
- [x] `backend/app/rules.py`: copy từ `.claude/skills/vn-pii-detection/patterns.py` (self-check chuyển sang `backend/tests/test_rules.py`)
- [x] `backend/app/ai_ner.py`: `PERSON → Customer`; gộp các `LOCATION` liền kề → `Address` theo luật trong skill (≥ 2 phần hoặc có dấu hiệu cấp nhà: số/ngõ/hẻm/thôn…); chia chunk ≤ 1500 ký tự, cộng lại offset
- [x] `Entity` có `source`, `score`, `sources` (danh sách lớp cùng phát hiện)

### Điều phối (`backend/app/pii.py`)
- [x] `detect(text, ner)`: chạy các lớp → gộp → lan truyền. Tham số `mode` nằm ở API: request `deep` vẫn trả `mode: "fast"` cho tới step 3 (không bao giờ khai man)
- [x] Gộp: union, xử lý chồng lấn theo skill (nhiều lớp đồng ý > span dài hơn > ranh giới `rule > ner > llm`)
- [x] Lan truyền: (a) mọi lần xuất hiện khác của giá trị đã tìm; (b) `danh xưng + tên gọi` (anh/chị/ông/bà/em/cô/chú + từ cuối của tên đã tìm), có phân biệt hoa thường; (c) tên VIẾT HOA ↔ dạng thường
- [x] Gắn `page` cho mỗi entity

### Ẩn danh hóa (`backend/app/mask.py`)
- [x] `Vault` theo skill `pseudonymization` (đánh số theo thứ tự đọc; normalize key)
- [x] `known_values_pass`; `VAULTS` theo conversation (in-memory, comment `ponytail:`); `apply_overrides`

### API
- [x] `/api/scan?mode=fast` trả `{blocked, pages, entities:[{id,label,text,start,end,page,source,sources,score}], masked_preview, stats}`
- [x] Lưu text + entities theo `attachment_id` ở server

### Đánh giá + test
- [x] `backend/scripts/eval_layers.py`: recall/precision theo **từng lớp và tổ hợp** (`rules`, `ner`, `rules+ner`, `rules+ner+propagation`) trên mọi fixture, in bảng
- [x] `backend/tests/test_pii.py`: ngưỡng recall `fast` mode; file không nhạy cảm → không có `Customer`/`IdentityNumber`
- [x] `backend/tests/test_mask.py`: round trip; nhất quán; **leak test** (không giá trị nào trong `expected.json` thuộc nhóm `fast` xuất hiện trong output đã mask); tin nhắn gõ tay chứa tên đã biết → bị mask

## Definition of Done

```bash
make test
.venv/bin/python backend/scripts/eval_layers.py       # bảng theo lớp; rules+ner+propagation:
                                     #   recall Customer ≥ 0.95, ID/Phone/Email/BankAccount = 1.00
curl -s -F file=@backend/fixtures/hop_dong_tin_dung.pdf "localhost:8000/api/scan?mode=fast" | .venv/bin/python -m json.tool | head -40
# entity tên có source "ner", masked_preview không còn tên/CCCD thật
```

## Rủi ro / ghi chú
- `backend/tests/test_api.py` dùng `TestClient(app)` không `with` nên không load model (chạy nhanh, không cần GPU). Test cần NER thì load model ở fixture `scope="module"` như `backend/tests/test_models.py` và gắn `@pytest.mark.gpu`.
- Khi tắt server, đừng `pkill -f "uvicorn ..."` trong cùng một lệnh shell: pattern sẽ khớp luôn shell đó. Dùng `ss -ltnp | grep :8000` để lấy PID.
- `Health`/`Income` chưa có ở step này (chỉ LLM bắt được). Đó là lý do có step 3, nên leak test step này loại trừ 2 nhãn đó.
- NER bắt nhầm tên tổ chức/địa danh công cộng thành PERSON: chấp nhận (ưu tiên recall), user tắt được trong UI. Ghi số lượng false positive vào bảng tiến độ.

## Kết quả (2026-11-28)

```
layers                    recall* precision   Customer
rules                        0.77      1.00       0.40
ner                          0.42      0.92       0.90
rules+ner                    0.96      0.96       0.90
rules+ner+propagation        1.00      0.96       1.00   ← fast mode, 64 ms / hợp đồng 2 trang
```
- False positive duy nhất: "số 1 Lê Lợi, TP Huế" (địa chỉ cửa hàng trong báo cáo), cần ngữ cảnh nên để LLM xử lý.
- NER tự bắt cả tên gọi tắt "Hương", "Sơn"; lan truyền lo phần "Anh Anh" và gắn tên gọi tắt vào đúng người (`ref`).
