# Step 8: dữ liệu tiếng Anh + bệnh, chấm độc lập bằng PhoNER_COVID19

Model trong trình duyệt (Qwen3-0.6B fine-tune) gặp CV tiếng Anh thì lặp và gắn Health cho "AI model", "Python". Lưới chặn ngữ cảnh
(`plausible()`, Health cần từ y tế trong 160 ký tự, Income cần số hoặc từ tiền) đã chặn được lỗi đó. Bước này sửa từ gốc: thêm dữ liệu
train, rồi chấm trên một bộ dữ liệu do người ngoài gán nhãn.

## Dữ liệu mới (`backend/distill/gen_en.py`, Qwen3-4B Q8 viết, 2700 tài liệu)

| Loại | Số tài liệu | Ghi chú |
|---|---|---|
| Tiếng Anh: CV, email, hợp đồng, đơn bảo hiểm, … | 839 | CV không bao giờ có Health |
| Trộn Việt-Anh | 166 | |
| Không có dữ liệu cá nhân (tài liệu kỹ thuật, tin công ty, …) | 509 | dạy model trả về rỗng |
| Tiếng Việt kể triệu chứng (`vi-case`) | 548 | ho, sốt, khó thở, … |
| Tiếng Việt: tâm thần, khuyết tật, cấy ghép, thủ thuật (`vi-sensitive`) | 638 | ý định tự sát, rối loạn lưỡng cực, ghép thận, … |

Nhãn chỉ lấy từ giá trị đã cài vào đề (cùng các biến thể tên, tên viết tắt, và rules cho số điện thoại, email, CCCD), không lấy từ lời của 4B.
Bỏ cả tài liệu khi:
- 4B chép lại danh sách đề;
- thiếu một giá trị đã cài;
- có tên bệnh trong danh sách 473 tên bệnh mà không được cài (`recheck` chạy lại kiểm tra này cho tài liệu cũ);
- có "Dr./Mr. …" hoặc lương tự bịa ra.

Khoảng 60% bị bỏ, với nhóm `vi-sensitive` là 87%.
Không cụm nào trong danh sách bệnh trùng với tập eval hay test (có kiểm bằng code). Tên người trong mọi tập chấm bị loại khỏi dữ liệu train.

## Chấm độc lập: PhoNER_COVID19 (`backend/scripts/eval_phoner.py`)

VinAI, NAACL 2021: tin COVID-19 tiếng Việt, người ngoài gán nhãn. Chỉ dùng cho nghiên cứu, không được phân phối lại: dữ liệu tải vào
`data/phoner/` (không vào git), ở đây chỉ báo điểm. Ghép 20 câu thành 1 tài liệu, cả pipeline deep. NAME → Customer, SYMPTOM_AND_DISEASE → Health
(bị che bởi nhãn nào cũng tính là không lộ). Over-mask = LOCATION/ORGANIZATION/DATE bị che thành người hoặc bệnh.

**Chọn model bằng phần dev, phần test chỉ chấm một lần ở cuối.**

## Chọn model (Python bf16, dev)

| Model | eval tự viết | PhoNER dev NAME | PhoNER dev bệnh |
|---|---|---|---|
| soup (v1, đang chạy) | 0.965 | 0.968 | 0.527 |
| student_v2 (thêm Anh + triệu chứng) | 0.915 | 0.973 | 0.544 |
| avg(soup, v2) 70/30 | 0.951 | 0.979 | 0.610 |
| avg(soup, v3) 70/30 (thêm tâm thần, khuyết tật) | 0.951 | 0.979 | 0.616 |
| **avg(soup, v3) 50/50 → v2** | 0.951 | 0.979 | **0.654** |

student_v2 quên mảng tâm thần (vì danh sách triệu chứng chỉ có bệnh thể chất), nên mới có thêm nhóm `vi-sensitive`.
`average.py` nhận trọng số của model đầu.

## Kết quả cuối (chấm một lần)

Chrome, WebGPU, 4-bit (`eval_web.py`), v1 → v2:

| Tập | recall | precision |
|---|---|---|
| eval | 0.965 → 0.951 | 0.821 → 0.855 |
| test | 0.941 → 0.941 | 0.842 → 0.857 |
| english | 1.000 → 1.000 | 0.870 → **1.000** |
| fixtures | 1.000 → 1.000 | 0.909 → 0.893 |

PhoNER test (150 tài liệu, 318 tên, 1136 bệnh):

| | NAME | bệnh | over-mask LOC / ORG / DATE |
|---|---|---|---|
| v1, Python bf16 | 0.972 | 0.573 | 0.064 / 0.056 / 0.030 |
| v2, Python bf16 | 0.975 | 0.598 | 0.068 / 0.051 / 0.018 |
| v1, Chrome 4-bit | 0.943 | 0.606 | 0.082 / 0.053 / 0.028 |
| **v2, Chrome 4-bit** | **0.953** | **0.718** | 0.087 / 0.052 / 0.030 |

Bản trình duyệt (thứ người dùng chạy) bắt thêm 11 điểm bệnh. Ở dev, Python tăng mạnh hơn test (0.527 → 0.654 so với 0.573 → 0.598),
vì dev đã dùng để chọn model nên có phần lạc quan. Chrome bắt bệnh nhiều hơn Python và che nhầm địa điểm nhiều hơn chút (4-bit thoáng tay hơn).

Lỗi đo đã sửa: PhoNER có 491 từ không ở dạng NFC. Trình duyệt chuẩn hóa NFC như với mọi file nên vị trí lệch, lần chấm đầu báo tên 0.840.
Giờ `eval_phoner.py` chuẩn hóa NFC từng từ trước khi ghép.

## Còn hở

- Bệnh trong tin tức (PhoNER) vẫn sót khoảng 40%. Một phần do định nghĩa khác nhau: PhoNER gán mọi tên bệnh, VeilGuard chỉ cần bệnh
  gắn với một người.
- v2 gắn Health cho bệnh trong tài liệu chung (cẩm nang phục hồi sau đột quỵ), và sót "có ý nghĩ tự tử" trong một phiếu tham vấn
  (v1 bắt được). Không thêm đúng cụm đó vào dữ liệu train để khỏi học tủ tập eval.
- Income dạng "3.500 USD", "hai trăm năm mươi nghìn" vẫn sót như v1.

## Chạy lại

```
cd backend
HF_HUB_OFFLINE=1 ../.venv/bin/python distill/gen_en.py 1600              # tiếng Anh + trộn
HF_HUB_OFFLINE=1 ../.venv/bin/python distill/gen_en.py 2150 vi-case      # cộng dồn tới 2150
HF_HUB_OFFLINE=1 ../.venv/bin/python distill/gen_en.py 2700 vi-sensitive
../.venv/bin/python distill/gen_en.py recheck
cd ..
.venv/bin/python backend/distill/train.py --out data/distill/student_v3                         # ~1 giờ 45, RTX 12 GB
.venv/bin/python backend/distill/average.py data/distill/soup data/distill/student_v3 data/distill/soup_v3_5 0.5
.venv/bin/python backend/scripts/eval_phoner.py data/distill/soup_v3_5 --dev
.venv/bin/python backend/distill/export_onnx.py data/distill/soup_v3_5                           # → frontend/models/VeilGuard/Qwen3-0.6B-PII-v2
```
