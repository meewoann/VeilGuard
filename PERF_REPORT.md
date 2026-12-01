# Báo cáo tăng tốc deep scan

Nhánh `perf/deep-scan-speed`, **đã merge vào main (`master`) ngày 2026-11-29** theo yêu cầu, profile mặc định `fast`. Mốc trước khi tối ưu: tag `baseline-perf-20261129`.

## Tóm tắt

| | Trước (`baseline`) | Sau (`fast`, mặc định trên nhánh này) |
|---|---|---|
| Deep scan hợp đồng 2 trang (3.694 ký tự), TB / p95 | **17,48 s / 17,54 s** | **2,75 s / 2,76 s** (nhanh gấp 6,4 lần) |
| Hồ sơ nhân sự 1 trang | 5,39 s | 0,92 s |
| Qua API trên server thật (`make dev`, gồm đọc PDF + HTTP) | ~17 s | 2,89 s |
| Recall tổng `eval_layers.py` | 1,00 | 1,00 (không đổi) |
| Recall các loại bắt buộc (CCCD, STK, SĐT, email) | 1,00 | 1,00 |
| Recall bệnh án / thu nhập (chỉ LLM bắt được) | 1,00 / 1,00 | 1,00 / 1,00 |
| Precision | 0,968 | 0,968 |
| Recall trên bộ hold-out (không dùng để tinh chỉnh) | 1,00 | 1,00 |
| Bộ nhớ GPU | 8,8–9,4 GB | 5,8 GB |
| `make test` (75 test) | 75 s | 18 s |

Cả hai mục tiêu đều đạt: **≤5 s**, và mục tiêu tham vọng **≤3 s**.

AI vẫn là lõi: vẫn là model Qwen3-4B-Instruct-2507, cùng nội dung chỉ dẫn và danh sách nhãn, và **đọc toàn bộ tài liệu**. Mọi đoạn đều qua LLM, không có regex hay heuristic nào chọn đoạn để bỏ qua. Phần nhanh lên đến từ cách chạy model:

1. **Prompt-lookup decoding:** output của bài toán trích xuất phần lớn là chép lại từ tài liệu, nên các token "đoán trước" lấy từ chính prompt được chấp nhận theo cụm.
2. **Output dạng dòng** thay vì JSON: ít token cú pháp hơn.
3. **Chunk lớn hơn:** ít lần prefill lại system prompt hơn.
4. **Backend llama.cpp** chạy chính model đó, lượng tử hóa Q8_0, trên CUDA.

**Quay về cấu hình cũ bằng một cờ:** `VEILGUARD_LLM_PROFILE=baseline`. Có thêm `hf-fast` (chỉ dùng transformers, 3,95 s) cho trường hợp không muốn thêm phụ thuộc llama.cpp. Profile `fast` tự lùi về `hf-fast` nếu chưa cài llama.cpp.

### Khuyến nghị: nên merge, với 3 điều kiện cần biết

- **Phụ thuộc mới (tùy chọn):** `llama-cpp-python` bản dựng sẵn cho CUDA 12, kèm runtime CUDA 12 từ pip (khoảng 600 MB, nằm cạnh CUDA 13 của torch, không xung đột). Chưa cài thì app vẫn chạy ở `hf-fast`.
- **llama.cpp cần `logits_all=True` để chạy prompt-lookup,** nên giữ một buffer khoảng 2,5 GB RAM (`n_ctx=4096`). Chế độ AI giả lập `local` vì vậy giới hạn ngữ cảnh 4.096 token; vượt quá thì trả lời "mở cuộc trò chuyện mới". Phần quét PII không bị ảnh hưởng: mỗi đoạn tối đa 2.400 ký tự.
- **Bộ đánh giá còn nhỏ:** 3 tài liệu cộng 2 tài liệu hold-out, khoảng 30 + 19 mục. Nên mở rộng bộ đánh giá trước khi tin số liệu này ở quy mô lớn.

Nếu muốn ít rủi ro nhất: merge nhưng đặt mặc định `VEILGUARD_LLM_PROFILE=hf-fast` (3,95 s, không thêm phụ thuộc).

## Phần cứng

- GPU NVIDIA GeForce RTX 3060 12 GB, driver 595.99.02
- CPU Intel Core i7-13700F (24 luồng), RAM 31 GB
- Python 3.10, torch 2.14.0+cu130, transformers 5.20.2, llama-cpp-python 0.3.19 (wheel cu124)

## Phương pháp đo

`backend/scripts/bench_deep.py`:
- Warm-up 1 lần, rồi đo lặp 3–5 lần mỗi file.
- Đo **toàn bộ** `pii.detect` ở chế độ deep (rules + NER + LLM + gộp + lan truyền), không chỉ riêng LLM.
- Ghi thời gian trung bình, p95, token vào/ra, bộ nhớ GPU; chấm recall bằng `eval_layers.score` trên chính kết quả vừa đo.
- Cờ `--holdout` chấm thêm 2 tài liệu hold-out (phiếu khám bệnh, ủy nhiệm chi). Hai tài liệu này được viết trong đêm và **không dùng để chọn cấu hình**.

Mọi lần đo nằm trong `logs/perf/results.jsonl` (bị gitignore).

## Bảng thử nghiệm

Recall = recall tổng của pipeline deep. Bắt buộc = CCCD, STK, SĐT, email. Thời gian là hợp đồng 2 trang, trung bình / p95.

| # | Thử nghiệm | Thời gian | Recall | Bắt buộc | Bệnh án / thu nhập | Hold-out | Commit / nhánh | Kết quả |
|---|---|---|---|---|---|---|---|---|
| 0 | Baseline: fp16, JSON v5, chunk 1200, batch 4 | 17,48 / 17,54 | 1,00 | 1,00 | 1,00 / 1,00 | 1,00 | `17a95e2` | mốc |
| E1a | chunk 600, batch 8 | 16,45 / 16,52 | 1,00 | 1,00 | 1,00 / 1,00 | – | (chỉ cấu hình) | bỏ: −6%, batch lớn làm mỗi bước đắt hơn |
| E1b | chunk 400, batch 12 | 18,58 / 18,59 | 1,00 | 1,00 | 1,00 / 1,00 | – | (chỉ cấu hình) | bỏ: chậm hơn, precision 0,938 |
| E2 | Prompt-lookup 20/3 (batch 1) | 6,79 / 6,80 | 1,00 | 1,00 | 1,00 / 1,00 | – | `f24dc58` | **giữ**: output giống hệt greedy |
| E2b | Prompt-lookup 10/3 | 6,59 / 6,60 | 1,00 | 1,00 | 1,00 / 1,00 | – | (cấu hình) | bỏ: output lệch nhẹ do fp16, chỉ hơn 0,2 s |
| E3a | Output dạng dòng (prompt v6), không lookup | 11,22 / 11,24 | 1,00 | 1,00 | 1,00 / 1,00 | – | `4443edd` | giữ (để kết hợp) |
| E3b | Dạng dòng + lookup 20 | 4,65 / 4,65 | 1,00 | 1,00 | 1,00 / 1,00 | 1,00 | `4443edd` | **giữ**: đạt ≤5 s |
| E4 | Cache KV của system prompt | không nhanh hơn (chunk rỗng 0,39 → 0,43 s) | output đổi (157 → 195 token) | – | – | – | `exp/prefix-cache` `432989d` | bỏ |
| E5a | Qwen3-1.7B, dạng dòng + lookup | 2,33 / 2,34 | **0,933** | 1,00 | **0,50 / 0,50** | **0,79** | (cấu hình, `exp/smaller-llm`) | bỏ: vi phạm recall |
| E5b | Qwen3-0.6B, dạng dòng + lookup | 0,47 / 0,47 | **0,867** | 1,00 | **0 / 0** | **0,84** | (cấu hình) | bỏ: vi phạm recall, lỗi parse |
| E5c | Qwen3-1.7B, JSON + lookup | 5,52 / 5,52 | 1,00 | 1,00 | 1,00 / 1,00 | **0,89** | (cấu hình) | bỏ: precision 0,40, hold-out tụt |
| E6a | Dạng dòng + lookup + **chunk 2400** | 3,91 / 3,92 | 1,00 | 1,00 | 1,00 / 1,00 | 1,00 | (cấu hình → profile `hf-fast`) | **giữ** |
| E6b | … chunk 4000 (cả tài liệu một lượt) | 4,15 / 4,16 | 1,00 | 1,00 | 1,00 / 1,00 | 1,00 | (cấu hình) | bỏ: output dài hơn |
| E7 | Quét lookup 10/30, n-gram 2/4 | 3,90–4,22 | 1,00 | 1,00 | 1,00 / 1,00 | – | (cấu hình) | không hơn 20/3 |
| E8a | Speculative decoding với nháp Qwen3-0.6B | 5,26 (lượt LLM) | output giống hệt greedy | – | – | – | thăm dò, không giữ code | bỏ: chậm hơn prompt-lookup |
| E8b | `torch.compile(dynamic)` + lookup | 3,43 (lượt LLM, so với 3,88) | giống hệt | – | – | – | `cc422db` | giữ dạng **tùy chọn** (`VEILGUARD_LLM_COMPILE=1`): lần biên dịch đầu ~4,5 phút |
| E9a | llama.cpp Q8_0, không lookup | 4,94 | 1,00 | 1,00 | 1,00 / 1,00 | 1,00 | thăm dò | bỏ (để kết hợp) |
| **E9b** | **llama.cpp Q8_0 + lookup 10, dạng dòng, chunk 2400** | **2,75 / 2,76** | **1,00** | **1,00** | **1,00 / 1,00** | **1,00** | `6f8ef38`, đo lại tại `0a126a7` | **giữ → profile `fast`** |
| E9c | llama.cpp, lookup 5 / 15 / 20 | 3,02 / 2,75 / 3,02 | 1,00 | 1,00 | 1,00 / 1,00 | – | (cấu hình) | 10 ≈ 15, giữ 10 |
| ✓ | Kiểm tra cờ `baseline` ở HEAD | 16,83 / 16,85 | 1,00 | 1,00 | 1,00 / 1,00 | 1,00 | `4defbf9` | tái hiện đúng mốc |
| ✓ | Profile `hf-fast` ở HEAD | 3,95 / 3,95 | 1,00 | 1,00 | 1,00 / 1,00 | 1,00 | `4defbf9` | phương án không cần llama.cpp |

Ghi chú về kỹ thuật:
- **Batch cũ là nút thắt:** chạy tuần tự từng đoạn (batch 1) đã nhanh hơn batch 4 có padding (12,4 s so với 17,5 s). Mỗi bước sinh ở batch 4 mất khoảng 70 ms vì overhead của HF generate và attention có padding, trong khi giới hạn băng thông chỉ khoảng 22 ms.
- **Output dạng dòng:** giảm token ra từ 344 xuống 221 (bỏ cú pháp JSON, mỗi giá trị chỉ ghi một lần vì code đã tự tìm mọi vị trí xuất hiện).

## Các hướng thất bại và lý do

- **Batch lớn hơn (E1):** khi decode bị overhead chi phối, thêm một chuỗi vào batch tốn khoảng 4 ms mỗi bước. Lợi từ việc chia output ra nhiều chuỗi bị chi phí đó ăn mất.
- **Cache KV system prompt (E4):** không nhanh hơn, và prefill tách làm hai lượt khiến kết quả làm tròn fp16 khác đi, làm output đổi. Giữ trên nhánh `exp/prefix-cache` để tham khảo.
- **Model nhỏ hơn (E5):** nhanh (0,5–2,3 s), nhưng mất đúng phần mà LLM tồn tại để làm: bệnh án và thu nhập rớt về 0–0,5, hold-out tụt xuống 0,79–0,89. Các nhãn bắt buộc vẫn 100% nhờ NER và rules, nhưng recall tổng vượt giới hạn 1 điểm %.
- **Speculative decoding với model nháp (E8a):** mỗi bước của model nháp 0.6B cũng chịu overhead HF, nên chậm hơn prompt-lookup vốn có "nháp miễn phí" từ chính tài liệu.
- **torch.compile (E8b):** nhanh hơn 12% nhưng lần biên dịch đầu mất khoảng 4,5 phút. Không bật mặc định vì mỗi lần restart server hay chạy test GPU đều phải chờ. CUDA graph (`reduce-overhead`) không dùng được cùng prompt-lookup, vì độ dài mỗi lượt kiểm tra thay đổi liên tục.
- **Sự cố hạ tầng:** lần cài `llama-cpp-python` đầu tiên quá 10 phút và bị dừng (tải trùng lúc với file GGUF 4 GB). Cài lại ở chế độ nền thì thành công. llama-cpp-python 0.3.19 lỗi khi `logits_all=False`; đã bật `logits_all=True`, vốn cũng bắt buộc cho prompt-lookup.

## Tái hiện

```bash
git checkout perf/deep-scan-speed
make setup && make setup-gguf          # venv + llama.cpp (tùy chọn)
make models                            # NER, Qwen3-4B fp16, GGUF Q8 (~12 GB tổng)
# tắt `make dev` nếu đang chạy (VRAM)
make bench PROFILE=fast                # ~2,75 s, recall 1,00, hold-out 1,00
make bench PROFILE=hf-fast             # ~3,95 s
make bench PROFILE=baseline            # ~17 s (cấu hình cũ)
.venv/bin/python backend/scripts/eval_layers.py          # bảng recall theo lớp, profile đang bật
VEILGUARD_LLM_PROFILE=baseline make test                 # 75 test, cả 3 profile đều xanh
# từng thử nghiệm: bench_deep.py --label X --set KEY=VALUE, ví dụ
.venv/bin/python backend/scripts/bench_deep.py --label E3b --profile baseline --set OUTPUT_FORMAT=lines --set PROMPT_LOOKUP=20 --holdout
```

## Giả định đã tự quyết

1. **"main" là `master`.** Repo dùng tên `master`. Không đổi tên, vì đổi tên là gỡ một ref nhánh, gần với "xoá nhánh" đã bị cấm. Đã ghi rõ trong `CONTRIBUTING.md`.
2. **Loại "thẻ" (số thẻ ngân hàng) chưa tồn tại** trong nhãn, rules và bộ đánh giá. Nhóm bắt buộc được đo trên CCCD, STK, SĐT, email. Thêm nhãn số thẻ là tính năng mới; nên làm ở nhánh `feat/`, không trộn vào việc tối ưu tốc độ.
3. **"Recall tụt không quá 1 điểm %":** bộ đánh giá có 30 lần xuất hiện, sót 1 lần đã là 3,3 điểm, nên thực chất là **không được sót lần nào**. Áp dụng đúng như vậy, và thêm bộ hold-out để chống việc chỉ khớp riêng bộ test.
4. **"Tài liệu 2 trang"** là `hop_dong_tin_dung.pdf`. Thời gian đo là toàn bộ `pii.detect` deep, không chỉ riêng LLM.
5. **Đêm nay chỉ được merge một lần** (lần đó dùng cho `chore/git-conventions`). Vì vậy kết quả từ các nhánh `exp/` không được merge sang `perf/`. Phần llama.cpp được viết thẳng trên `perf/` sau khi thăm dò cho kết quả tốt. Các nhánh `exp/smaller-llm` và `exp/llama-cpp` không có commit riêng (thử nghiệm chỉ đổi cấu hình hoặc dùng script thăm dò); không xoá được nhánh nên để nguyên.
6. **Chọn Q8_0 thay vì Q6_K/Q4** để giảm rủi ro độ chính xác. Q6/Q4 chưa thử và có thể nhanh hơn nữa.
7. **Mặc định trên nhánh là `fast`,** có đường lùi về `hf-fast`. Đã chạy `make test` với cả 3 profile.
8. **Tài nguyên đã thêm vào máy** (chỉ trong `.venv` và `~/.cache/huggingface`): `llama-cpp-python`, `diskcache`, `nvidia-cuda-runtime-cu12`, `nvidia-cublas-cu12`, `nvidia-cuda-nvrtc-cu12`, file GGUF Q8 (4 GB). Thêm Qwen3-1.7B và Qwen3-0.6B (khoảng 5 GB) chỉ dùng cho E5, có thể xoá khỏi cache nếu cần chỗ.

---

# Bản trình duyệt: cache model + PWA (2026-11-30, nhánh `feat/model-cache-ux`)

Đo bằng `backend/scripts/cache_check.py` trên Chrome 158 (Linux, RTX 3060, WebGPU bật bằng cờ), profile mới tinh,
`make web-serve` (Cloudflare Pages giả lập, cùng `_headers`). Kết quả gốc: `logs/perf/cache_check.json`.

| Bước | Kết quả | Yêu cầu |
|---|---|---|
| Lần đầu: có kết quả quét nhanh (rules) sau khi mở PDF | 0,1 s | dùng được ngay |
| Lần đầu: NER (254 MB) tải xong, tài liệu đang mở tự quét lại có NER | 7,5 s | |
| Lần đầu: Qwen (3,7 GB) tải + khởi tạo, file đã duyệt tự quét sâu lại | 414 s (~9 MB/s) | tải nền, có tiến độ + ETA |
| Ghi cache lỗi | 0 | |
| **Đóng Chrome, mở lại: cả 2 model sẵn sàng** | **8,6 s** (NER 1,2 s, LLM 6,8 s), đọc từ máy, 0 file model tải lại | ≤ 15 s |
| **Bản PWA đã cài (cửa sổ riêng, standalone)** | **8,9 s**, đọc từ máy, 0 file model tải lại | ≤ 15 s |
| Hạn mức lưu trữ / đã dùng | 14 GB / 4 GB | cảnh báo nếu < 5 GB |
| persisted (tab thường → sau khi cài app) | false → **true** | cảnh báo khi false |

- Cache Storage ghi được file 2 GB của Qwen không lỗi và giữ qua lần mở lại → **không làm OPFS** (bước 4 chỉ làm khi bước 1
  chỉ ra lỗi ghi file lớn). Nếu sau này có lỗi, `env.customCache` trong `frontend/local/worker.js` đã là chỗ cắm OPFS.
- Chrome chỉ cấp persisted cho trang đã cài/được dùng nhiều: ở tab thường UI cảnh báo và gợi ý "Cài ứng dụng".
- Cài qua CDP (`PWA.install`) mặc định mở trong tab; nút cài trên trang mở cửa sổ riêng, nên script đặt `displayMode: standalone`.

---

# Bản trình duyệt: Qwen3-0.6B fine-tune thay Qwen3-4B, hết giật (2026-12-01)

Tải 3,7 GB → 359 MB, quét sâu hợp đồng 28 s → 6,6 s, mở lại trang 8,6 s → 3,0 s, VRAM 6,8 → 1,3 GB, recall không tụt.
Số đo, cách làm và giới hạn: [docs/step-6-formats-progress-small-llm.md](docs/step-6-formats-progress-small-llm.md).
Gốc: `logs/perf/distill_*.json`, `logs/perf/web_vs_server.json`, `logs/perf/cache_check.json`.
