# Step 3: Lớp LLM hiểu ngữ cảnh (scan `deep`)

**Mục tiêu:** Thêm LLM chạy trên máy (Qwen3-4B-Instruct) để bắt những thứ chỉ AI hiểu ngữ cảnh mới thấy: bệnh án, thu nhập, tên gọi tắt, địa chỉ cá nhân hay địa danh công cộng. Có lớp chống bịa và bảng số liệu chứng minh mỗi lớp AI đóng góp gì.

**Skills dùng:** `veilguard-daily-step`, `local-ai-models`, `vn-pii-detection`

## Checklist

### LLM layer (`backend/app/ai_llm.py`)
- [x] Prompt hệ thống theo `local-ai-models` (bản đã benchmark), để trong 1 hằng số
- [x] Chia chunk theo đoạn (≤ ~1000–1500 ký tự, chồng 1 câu giữa các chunk để không cắt đôi tên)
- [x] Parse JSON chịu lỗi; parse fail → log `llm_parse_fail` (không log nội dung), chunk đó vẫn có NER + rules
- [x] **Kiểm chứng:** giữ entity chỉ khi `text` có nguyên văn trong chunk → map ra mọi offset; label lạ hoặc ID sai format → `Sensitive`
- [x] Batched generation (left padding, 4 chunk/lượt). Hợp đồng 4 chunk = 1 batch nhưng vẫn 16,9s (output dài): batching không giảm thêm được, UI làm "fast trước, deep sau"

### Tích hợp
- [x] `detect(mode="deep")` thêm lớp LLM vào gộp + lan truyền; `sources` hiện `["ner","llm"]` khi cả hai đồng ý
- [x] `/api/scan?mode=deep` (UI gọi 2 lần: `fast` trước, `deep` sau)
- [x] `asyncio.Lock` + `run_in_threadpool` quanh GPU; deadline (`VEILGUARD_DEEP_TIMEOUT_S`, mặc định 120s) kiểm tra giữa các batch → trả kết quả `fast` + `warnings`, **không** im lặng
- [x] `GET /api/config` báo thời gian warm-up, VRAM

### Đánh giá (kết quả chính của dự án)
- [x] `backend/scripts/eval_layers.py` thêm cột `llm`, `rules+ner+llm`, `all` (+lan truyền); in bảng recall/precision theo nhãn + thời gian chạy
- [x] Ghi bảng kết quả thật vào `docs/README.md` (thay dòng "dự kiến" trong bảng benchmark)
- [x] Thử 2–3 biến thể prompt, giữ bản tốt nhất, ghi lại số liệu từng bản trong bảng tiến độ
- [x] `backend/tests/test_pii.py` (`@pytest.mark.gpu`): deep mode bắt `Health`, `Income`, tên gọi tắt trong `hop_dong_tin_dung.pdf`; file không nhạy cảm không bị che "Bệnh viện Bạch Mai", "Hà Nội"
- [x] Leak test chạy ở deep mode với **toàn bộ** nhãn trong `expected.json`
- [x] Test chống bịa: giả lập LLM trả span không có trong text → bị loại

## Definition of Done

```bash
make test                         # gồm test gpu
.venv/bin/python backend/scripts/eval_layers.py               # all: recall ≥ 0.95 tổng, 1.00 cho ID/Phone/Email/BankAccount,
                                             #      Health/Income ≥ 0.9; in thời gian deep scan mỗi file
curl -s -F file=@backend/fixtures/hop_dong_tin_dung.pdf "localhost:8000/api/scan?mode=deep" | .venv/bin/python -m json.tool | grep -E '"(label|source)"' | sort | uniq -c
```

## Rủi ro / ghi chú
- Từ step 2: `pii.detect(text, ner)` cần thêm tham số `llm`; `merge()` đã giữ `sources` qua nhiều lần gộp, chỉ cần thêm ứng viên `source="llm"`. `/api/scan` đã có tham số `mode` và trả `mode` thực tế.
- Từ step 2: phép gộp là union nên LLM chưa "phủ quyết" được NER. Ca "số 1 Lê Lợi, TP Huế" (địa chỉ cửa hàng) cần cơ chế: Address chỉ do NER bắt, không có nhãn neo, và LLM nói không phải địa chỉ cá nhân → hạ `score`, UI để sẵn trạng thái bỏ chọn (vẫn ưu tiên recall: không tự xóa).
- Deep scan chậm (~5s/1000 ký tự). Nếu batching chưa đủ thì giữ trải nghiệm "fast trước, deep sau" ở UI. llama.cpp/vLLM chỉ làm khi thực sự cần.
- LLM bỏ sót tên mà NER bắt được (đã thấy lúc benchmark), nên tuyệt đối không bỏ lớp NER khi đã có LLM.

## Kết quả (2026-11-28)

So sánh prompt (riêng lớp LLM, 3 fixture):

| Bản | Thay đổi | recall* | Customer | DOB | Income | giây |
|---|---|---|---|---|---|---|
| v1 | bản benchmark ban đầu | 0,65 | 0,50 | 0,67 | 0,50 | 14,6 |
| v2 | nhãn dạng gạch đầu dòng, "mọi người, mọi lần xuất hiện", ví dụ chung | 0,81 | 0,80 | **0,00** | 1,00 | 19,0 |
| v3 | v2 + "trả rỗng nếu không có" | 0,81 | 0,80 | 0,00 | 1,00 | 19,2 |
| v4 | v2 + ví dụ ngày sinh | 0,81 | 0,80 | 0,00 | 1,00 | 19,3 |
| **v5** | v4 + liệt kê các loại ngay câu đầu | **0,92** | 0,80 | **1,00** | 1,00 | 22,5 |

Model 4B rất nhạy cách trình bày: v2 làm mất hẳn ngày sinh cho tới khi v5 nêu lại ở câu đầu. Ví dụ trong prompt dùng giá trị chung, không lấy từ fixture.

Pipeline đầy đủ: xem bảng trong `docs/README.md`. Deep: recall 1,00, precision 0,97.
