> Từ step 6, LLM trong trình duyệt là Qwen3-0.6B fine-tune do site phục vụ (359 MB), không còn tải Qwen3-4B từ Hugging Face; số liệu 4B bên dưới là mốc cũ.

# Step 5: Chạy toàn bộ AI trên trình duyệt người dùng (local-first) + deploy Cloudflare Pages

**Mục tiêu:** Người dùng chỉ cần mở URL: PDF được đọc, quét bằng AI và che ngay trong trình duyệt của họ (GPU qua
WebGPU, CPU qua WASM). Không có backend nào nhận tài liệu, máy chủ của mình tắt hẳn web vẫn chạy. Giữ nguyên giao
diện và chức năng; backend Python giữ lại làm baseline (`?api=server`).

## Kiến trúc

```
Trình duyệt người dùng (site tĩnh trên Cloudflare Pages, HTTPS)
 app.js (UI cũ, gọi qua 1 lớp api)
   └─ local/gateway.js      port của backend/app/main.py: scan · preview · chat · vault · leak guard
        ├─ pdf.js (worker riêng)                 trích text, chặn PDF scan/mật khẩu   (port pdf.py)
        └─ Web Worker local/worker.js            model chạy ở đây, UI không đơ
             ├─ 🤖 NER  NlpHUST electra (ONNX fp16, Transformers.js)  WebGPU nếu có shader-f16, không thì WASM
             ├─ 🧠 LLM  Qwen3-4B-Instruct-2507 (onnx-community, q4f16 / q4)  chỉ WebGPU
             └─ local/pipeline.js  rules · merge · lan truyền · LLM parse/validate (port 1:1, test so với Python)
Mạng: chỉ tải runtime (cdn.jsdelivr.net) và file model (site này cho NER, huggingface.co cho LLM). CSP chặn mọi đích khác.
Cache: Cache Storage của trình duyệt (`veilguard-models-v1`) + navigator.storage.persist(), lần sau không tải lại.
```

| Thành phần cũ (server) | Thay bằng (trình duyệt) | Kiểm chứng |
|---|---|---|
| PyMuPDF | pdf.js 6.5 | `frontend/tests/pdf.test.mjs`: cùng text trên mọi fixture (trừ chuỗi nhiều dấu cách), cùng lý do chặn |
| NER PyTorch | ONNX fp16 + Transformers.js 4.3.2, offset tự căn từ token WordPiece | `ner.test.mjs`: cùng thực thể + điểm như PyTorch trên mọi fixture |
| llama.cpp Q8 Qwen3-4B-2507 | Transformers.js + `onnx-community/Qwen3-4B-Instruct-2507-ONNX` (cùng model, lượng tử 4-bit) | `bench_web.py` |
| rules/pii/mask/assistant | `local/pipeline.js` | `parity.test.mjs`: 31 phép so khớp tuyệt đối với Python |

**Quyết định**
- *WebLLM vs Transformers.js:* bản MLC chính thức chỉ có Qwen3-4B đời cũ (hybrid thinking), bản 2507 chỉ có bản cộng
  đồng 0 lượt tải. `onnx-community` có đúng Qwen3-4B-Instruct-2507, chạy được cả WebGPU lẫn WASM, và dùng chung thư viện
  với NER → chọn Transformers.js.
- *NER fp16, không int8:* int8 (kể cả per-channel) nhỏ bằng nửa nhưng cắt cụt 1 tên ở bộ hold-out ("TRẦN QUỐC" → "TRẦN").
  fp16 cho đúng kết quả PyTorch. 254 MB, tải 1 lần.
- *File > 25 MiB:* Cloudflare Pages giới hạn 25 MiB/file → model NER cắt thành 13 phần, worker ghép lại qua
  `env.fetch` (stream, có tiến trình), Transformers.js tự cache.
- *Không có WebGPU (hoặc chỉ WebGPU phần mềm):* NER chạy WASM + rules, lớp LLM báo rõ "không khả dụng" (fail honest).
  Qwen 4B không vừa giới hạn bộ nhớ 4 GB của WASM32. RAM < 6 GB cũng không bật LLM.
- *Máy này (Linux + NVIDIA):* Chrome không bật `shader-f16` → LLM dùng bản q4 (3,8 GB) thay vì q4f16 (2,9 GB).
  Windows/macOS thường có f16.

## Các trang

| Trang | Nội dung |
|---|---|
| `index.html` | Landing (`landing.css`, `landing.js`): khung demo chuyển bản gốc ↔ bản gửi cho AI, không gửi gì. Kiểm tra: `backend/scripts/landing_check.py` |
| `anonymize.html` | Chọn PDF → kiểm tra → copy/tải bản đã ẩn danh (.txt); không gửi gì cho AI |
| `chat.html` | Chatbot giả lập (`?api=server` = backend Python, `?debug` hiện thêm AI giả lập trong trạng thái) |

Hai trang app dùng chung `app.js`, `dialogs.js` (hộp thoại + sprite icon) và `style.css`. Font Be Vietnam Pro và icon Lucide tự host
(`assets/fonts`, `icons/lucide.svg`): không nới CSP, không gọi Google Fonts. Trên Pages, `chat.html` chạy ở `/chat`.

## Bản public

**https://veilguard.pages.dev** (Cloudflare Pages, deploy 2026-11-29). Chỉ file tĩnh: máy chủ của mình tắt vẫn chạy.

## Chạy

```bash
make setup-web        # Node 22 vào .tools/ + npm deps (chỉ dùng cho test và deploy; site không cần build)
make test-web         # pipeline JS == pipeline Python (CPU)
make web-serve        # http://127.0.0.1:8080, chỉ file tĩnh, không backend
.venv/bin/python backend/scripts/ui_smoke.py            # E2E trên Chrome có GPU (cần màn hình) + kiểm tra mạng
.venv/bin/python backend/scripts/ui_smoke.py --no-gpu   # E2E máy không GPU
.venv/bin/python backend/scripts/bench_web.py --side server    # cần make dev ở 8000 (tắt trước khi đo browser)
.venv/bin/python backend/scripts/bench_web.py --side browser   # [--no-gpu]; in bảng so sánh cả hai
make deploy           # Cloudflare Pages (cần `npx wrangler login` một lần)
```

## Kết quả (2026-11-29, `backend/scripts/bench_web.py`, 5 fixture gồm 2 hold-out, RTX 3060 12 GB, Chrome 158 Linux)

| | Cũ: server Python (llama.cpp Q8) | Mới: trình duyệt, WebGPU (LLM q4) | Mới: trình duyệt, không GPU (WASM) |
|---|---|---|---|
| Recall mọi nhãn | 1,00 | **1,00** | 0,84 (Health/Income = 0: cần LLM, báo rõ "fast") |
| Recall trừ Health/Income | 1,00 | 1,00 | 1,00 |
| CCCD · STK · SĐT · email · MST | 1,00 | 1,00 | 1,00 |
| Precision | 0,941 | 0,942 | 0,935 |
| Deep scan hợp đồng 2 trang | 2,4 s | **28 s** | 3,9 s (chỉ NER + rules) |
| Hồ sơ / phiếu khám / ủy nhiệm chi (1 trang) | 0,8 / 1,0 / 1,4 s | 12 / 14 / 11 s | 0,5–0,6 s |
| Kết quả quét nhanh (rules + NER) | ngay | ngay (rules ngay, NER khi đã nạp) | ngay |
| Nạp model (đã cache) | ~4 s lúc khởi động server | 8 s | 2 s |
| Tải lần đầu | không (máy chủ) | NER 254 MB + Qwen 3,8 GB (≈6 phút ở 11 MB/s) | NER 254 MB |
| RAM khi đã nạp | 3,0 GB (process server) | 9,9 GB (Chrome) | 2,4 GB |
| VRAM | 5,6 GB | 6,8 GB | 0 |

- **Độ chính xác giữ nguyên** sau khi sửa 2 điểm đo được trên trình duyệt: prompt thêm ví dụ (model 4-bit chép cả tài liệu) và
  `validate()` nhận phần nguyên văn của mục bị gộp (Health 0,6 → 1,0). Sửa thứ hai áp dụng cả server (không đổi kết quả server).
- **Chậm hơn ~10×:** ORT WebGPU + q4 không có `shader-f16` (Chrome Linux/NVIDIA) giải mã ~10 token/s, so với llama.cpp CUDA có
  prompt-lookup. Máy có f16 (đa số Windows/macOS) chạy q4f16 nhẹ hơn, nhanh hơn; chưa đo được ở đây. Người dùng vẫn thấy kết
  quả quét nhanh ngay, lớp 🧠 bổ sung sau.
- **Không GPU:** NER chạy WASM, kết quả không đổi so với PyTorch; lớp LLM tắt và UI/warning nói rõ.
- **Mạng (ui_smoke, cả 2 chế độ trình duyệt):** 15 request khi model đã cache, chỉ tới site + `cdn.jsdelivr.net`; lần đầu thêm
  `huggingface.co`/`*.hf.co` (file Qwen). 0 request có body, 0 URL chứa giá trị nhạy cảm. Model NER không bao giờ hỏi HF
  (Transformers.js 4.3.2 dò `tokenizer_config.json` trên hub dù `local_files_only`, worker trả lời bằng file local).
- **OOM GPU** (thử khi server cũ còn giữ 5,7 GB): worker được khởi động lại sạch, lượt deep trả kết quả NER + cảnh báo
  "không đủ bộ nhớ GPU", không treo, không gửi gì.

- **Sau deploy:** lần đầu trên Pages mọi model lỗi vì `_headers` áp CSP cho cả worker mà thiếu `blob:` (onnxruntime nạp
  module wasm qua blob URL). Server tĩnh local không gửi header nên không lộ. Đã thêm `blob:` vào `script-src`, `make web-serve`
  chạy `wrangler pages dev` để test local đúng header như Pages. E2E trên https://veilguard.pages.dev xanh cả 2 chế độ.

- **Chrome trên Linux tắt WebGPU mặc định** (Windows/macOS bật sẵn): mở bình thường thì không có lớp LLM. Test E2E luôn chạy
  Chrome với cờ nên không thấy. App tự hiện
  hộp thoại hướng dẫn (trang web không được đổi cờ hay link tới `chrome://`, nên chỉ có nút Copy địa chỉ); bật xong mở lại là
  tự tải Qwen. Đo trên Chrome 158 + RTX 3060: chỉ cần `#enable-vulkan`; riêng `#enable-unsafe-webgpu` không có tác dụng.

## Cache model + PWA (2026-11-30)

- **Chẩn đoán:** lúc khởi động gọi `persist()` + `estimate()`. Sidebar có dòng 💾 (còn được phép bao nhiêu GB, persisted
  hay chưa) và mỗi model ghi rõ "đọc từ máy" hay "tải từ mạng" (kiểm tra **đủ mọi file** của model trong Cache Storage).
  Cảnh báo đỏ khi hạn mức < 5 GB hoặc persisted = false. Ghi cache qua `env.customCache` để lỗi (quota…) hiện lên UI và console.
- **PWA:** `manifest.webmanifest`, icon, `sw.js`, nút "⬇ Cài ứng dụng"; cài xong gọi lại `persist()`. Service worker chỉ cache
  app shell + runtime đã pin phiên bản trên jsDelivr, không đụng request có body; model do Transformers.js tự cache.
- **Dùng được khi đang tải:** rules ngay, NER sau vài giây (tài liệu đang mở tự quét lại), LLM tải nền với GB + tốc độ + ETA.
  LLM xong: hộp kiểm tra và file đã duyệt chưa gửi đều tự quét sâu lại. Nhãn ⚡ Quét nhanh / 🧠 Quét sâu ở hộp kiểm tra,
  chip đính kèm và tin nhắn.
- **Đo:** mở lại Chrome 8,6 s, bản PWA 8,9 s (≤ 15 s), 0 file model tải lại. Chi tiết: `PERF_REPORT.md`. Không cần OPFS.
- Kiểm tra: `.venv/bin/python backend/scripts/cache_check.py` (profile mới, tải ~4 GB) hoặc `--keep-profile`.

## Giới hạn / việc sau
- Deep scan trên trình duyệt 11–28 s. Hướng tăng tốc: WebLLM (MLC) khi có bản Qwen3-4B-2507 chính thức, hoặc model nhỏ hơn
  fine-tune cho PII; KV-cache phần system prompt dùng lại giữa các đoạn.
- RAM ~10 GB khi nạp LLM: Transformers.js giữ bản weights trong JS. Máy 8 GB nên dùng chế độ không LLM.
- Runtime lấy từ jsDelivr (pin phiên bản); có thể tự host nếu cần chạy không phụ thuộc CDN.
