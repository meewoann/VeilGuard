# VeilGuard

Gateway chặn tài liệu (PDF, Word, Excel, PowerPoint, văn bản) trước khi chúng tới các nền tảng AI. **AI chạy ngay trên máy** tự tìm dữ liệu nhạy cảm, thay bằng mã (`Nguyễn Văn Anh → [Customer_1]`, `001090012345 → [IdentityNumber_1]`), rồi chỉ gửi bản ẩn danh. Người dùng vẫn nhờ AI giải quyết được việc, còn dữ liệu thật không rời khỏi máy.

Repo kèm một giao diện chat để demo. Bản web chat với **AI thật qua proxy Cloudflare**, chỉ gửi bản đã ẩn danh (xem [Chat proxy](#chat-proxy)). Bản server Python (`?api=server`) và `?assistant=echo|local` dùng **AI giả lập**, không gọi dịch vụ nào.

## Chạy

Cần Linux, Python 3.10, GPU NVIDIA khoảng 9 GB VRAM. Không có GPU vẫn chạy được, nhưng chỉ còn lớp rules.

```bash
make setup      # tạo .venv + cài thư viện (torch CUDA 13)
make setup-gguf # tùy chọn: backend llama.cpp cho deep scan ~2,8 s (không có thì tự dùng hf-fast ~4 s)
make models     # tải model một lần: NER tiếng Việt + Qwen3-4B (fp16 + GGUF Q8)
make dev        # http://127.0.0.1:8000/chat (chat: Qwen trên máy trả lời; chat với AI thật: make web-serve)
make serve      # cho người khác trong mạng truy cập: http://<IP máy>:8000
```

Cấu hình qua biến môi trường, xem `.env.example`. Đáng chú ý:
- `VEILGUARD_LLM_PROFILE=fast|hf-fast|baseline`: tốc độ lớp LLM (2,8 s / 4 s / 17 s cho 2 trang, recall như nhau). Xem `PERF_REPORT.md`.
- `VEILGUARD_ASSISTANT=local`: AI giả lập dùng chính Qwen trên máy để trả lời thật trên bản ẩn danh.
- `VEILGUARD_MODELS=off`: chạy không cần GPU (chỉ lớp rules).
- `VEILGUARD_CORS_ORIGINS`: dùng khi host `frontend/` ở chỗ khác. Lúc đó sửa thẻ `<meta name="veilguard-api">` trong `index.html`.

## Bản trình duyệt: AI gì, nặng bao nhiêu

| Model | Tải một lần | Chạy trên |
|---|---|---|
| NER tiếng Việt (ELECTRA) | 254 MB | CPU hoặc GPU |
| Qwen3-0.6B fine-tune cho nhận diện PII | 359 MB (323 MB nếu GPU có f16) | WebGPU |

Tải từ chính site, lưu lại trên máy; mở lại mất khoảng 3 giây. Không có WebGPU thì chỉ chạy NER + rules và giao diện nói rõ.
Cách train, số liệu so với Qwen3-4B và giới hạn: [docs/step-6](docs/step-6-formats-progress-small-llm.md).

## Chat proxy

### Luồng dữ liệu

```
Trên máy người dùng                                         Cloudflare                     Nhà cung cấp
PDF / tin nhắn ─▶ NER + LLM + rules ─▶ bản ẩn danh ─▶ POST /api/chat ─▶ kiểm origin, mã, lượt ─▶ OpenRouter
   ▲                                 [Customer_1]…         (Pages Function)      │ lỗi/429/timeout  ├▶ Gemini, Nemotron
   └── khôi phục giá trị thật ◀── câu trả lời có mã ◀────── stream NDJSON ◀──────┘                  └▶ Groq, Cerebras
```

- Nhận diện và khôi phục chỉ chạy trên máy. Proxy chỉ nhận bản đã thay bằng `[Label_N]`, không ghi nội dung; log chỉ có thời gian, nhà cung cấp, mã lỗi.
- Trước khi gửi, gateway đối chiếu lại mọi giá trị thật đã biết; còn sót là chặn. Tài liệu chưa qua NER cũng bị chặn. Mục người dùng **tự bỏ che** trong hộp kiểm tra thì được gửi nguyên văn.
- Chưa quét sâu (LLM chưa chạy) vẫn gửi được, kèm cảnh báo: bệnh án và thu nhập có thể chưa được che.
- **`nemotron` (NVIDIA free trên OpenRouter) có thể dùng prompt để huấn luyện**; `openrouter` (Gemma) chỉ đi tới nơi cam kết không thu thập. Muốn chặt thì bỏ `nemotron` khỏi `CHAT_PROVIDERS`.
- **Gói free của Gemini cho phép Google dùng nội dung gửi lên và có thể có người đọc.** Chỉ dùng dữ liệu giả khi demo, hoặc bỏ `gemini` khỏi `CHAT_PROVIDERS`.

### Cài đặt một lần

1. Tạo key (cần ít nhất một; bên nào không có key thì proxy tự bỏ qua):
   - **OpenRouter:** https://openrouter.ai/settings/keys. Model miễn phí chỉ 50 lượt/ngày (1.000/ngày nếu đã nạp từ 10 USD), 20 lượt/phút, tính chung cả tài khoản.
   - **Groq:** https://console.groq.com/keys → *Create API Key*.
   - **Cerebras:** https://cloud.cerebras.ai → *API Keys*. Theo tài liệu ngày 2026-11-30 chỉ có gói thử 5 USD trong 30 ngày, không còn gói free vĩnh viễn.
   - **Gemini:** https://aistudio.google.com/apikey → *Create API key*.
2. Tạo database đếm lượt rồi chép `database_id` in ra vào `wrangler.toml` (chưa thay thì deploy lỗi):
   ```bash
   export PATH=$PWD/.tools/node/bin:$PATH
   npx wrangler d1 create veilguard-chat
   ```
3. Đặt secret (lệnh hỏi giá trị, không hiện ra màn hình), xong mới deploy:
   ```bash
   npx wrangler pages secret put OPENROUTER_API_KEY --project-name veilguard
   npx wrangler pages secret put GROQ_API_KEY     --project-name veilguard
   npx wrangler pages secret put CEREBRAS_API_KEY --project-name veilguard
   npx wrangler pages secret put GEMINI_API_KEY   --project-name veilguard
   npx wrangler pages secret put DEMO_ACCESS_CODE --project-name veilguard
   make deploy
   ```
   `DEMO_ACCESS_CODE`: đặt chuỗi khó đoán, từ 12 ký tự. Đổi mã = chạy lại lệnh `secret put` rồi `make deploy`.

Chạy trên máy: `cp .dev.vars.example .dev.vars`, điền key, mã và `ALLOW_LOCALHOST=1`, rồi `make web-serve`. `.dev.vars` không vào git.

### Đăng nhập

Chat với AI cần tài khoản (server kiểm tra ở mỗi tin nhắn); trang Ẩn danh thì không, vì không tốn token. Không có tự đăng ký: nút *Đăng ký* chỉ báo liên hệ dev team 3T.

- Tài khoản nằm trong bảng `users` của D1, lần chạy đầu được nạp từ `proxy/accounts.json` (chỉ có muối và mã băm, không có mật khẩu).
- Thêm hoặc đổi mật khẩu: `node proxy/accounts.mjs <tên> <mật khẩu>` in ra lệnh `wrangler d1 execute …` để chạy trên D1 thật. Xoá: `DELETE FROM users WHERE username = '…'` (phiên của tài khoản đó hết hiệu lực ngay).
- Phiên là cookie HttpOnly, 7 ngày; D1 chỉ giữ mã băm của cookie. Sai quá `BAD_CODES_PER_HOUR` lần mỗi giờ mỗi IP thì bị chặn.
- Lịch sử chat trong trình duyệt tách theo tài khoản. `make dev` dùng cùng danh sách tài khoản, phiên nằm trong RAM. `backend/scripts/login_check.py` kiểm tra cả luồng.

### Cài đặt của người dùng

Nút cài đặt trên mọi trang; trang chat có thêm **AI**, **Riêng tư**, **Kiểm tra** (`frontend/settings.js`, kiểm bằng `settings_check.py`).

- **API của tôi:** key của người dùng đi kèm từng tin nhắn qua proxy (`proxy/own.js`), dùng một lần, không lưu, không log. Chỉ gọi nhà cung cấp có sẵn trong danh sách hoặc địa chỉ https công khai, không theo redirect, lỗi thì báo chứ không chuyển sang bên khác. Vẫn cần đăng nhập; giới hạn riêng `OWN_LIMIT_PER_HOUR` (120).
- **Luôn che các từ này:** che trong tài liệu và tin nhắn dù các lớp phát hiện có thấy hay không (`mask_words` ở Python và JS).
- **Chỉ gửi khi đã quét sâu**, **lịch sử mất khi đóng tab**, ngôn ngữ và độ dài câu trả lời.
- **Kiểm tra:** thử từng phần, không gọi AI.

### Chỉnh

| Muốn đổi | Sửa trong `wrangler.toml` `[vars]`, rồi `make deploy` |
|---|---|
| Thứ tự / bỏ bớt nhà cung cấp | `CHAT_PROVIDERS = "openrouter,gemini,nemotron,groq,cerebras"` |
| Chat có hỏi mã truy cập hay không | `REQUIRE_ACCESS_CODE` (`"0"` = mở cho mọi người, đang dùng; `"1"` = hỏi `DEMO_ACCESS_CODE`). Trang `/dpo` luôn cần mã |
| Chat có cần đăng nhập hay không | `REQUIRE_LOGIN` (`"1"` = cần, đang dùng; `"0"` = không) |
| Lượt mỗi IP mỗi giờ (cả lớp sau một NAT dùng chung) | `RATE_LIMIT_PER_HOUR` (30) |
| Độ dài input / output | `MAX_INPUT_CHARS` (24000) · `MAX_OUTPUT_TOKENS` (2048) |
| Model hoặc endpoint | `GROQ_MODEL`, `GROQ_BASE_URL` (tương tự `OPENROUTER_`, `NEMOTRON_`, `CEREBRAS_`, `GEMINI_`); mặc định ở `proxy/config.js` |
| Số lần nhập sai mã mỗi giờ, thời gian chờ | `BAD_CODES_PER_HOUR` (30) · `PROVIDER_TIMEOUT_MS` (15000) |

Số lần gửi khi chưa quét sâu: mở `/dpo`, nhập mã truy cập demo.

### Kiểm thử

| Lệnh | Nội dung | Key thật |
|---|---|---|
| `make test-proxy` | Proxy thật trong `wrangler pages dev`, nhà cung cấp giả: streaming, chuỗi dự phòng, sai mã/hết lượt/sai origin, log không có nội dung | Không |
| `make test-leak` | Chrome thật, chặn `/api/chat`: không giá trị canary nào trong mọi request | Không |
| `make web-serve` + `.dev.vars`, rồi chat tay | Key, model id và hạn mức của từng nhà cung cấp | **Cần** |

### Câu cho hướng dẫn A4

Hiện không hỏi mã (`REQUIRE_ACCESS_CODE = "0"`): in link https://veilguard.pages.dev/chat kèm tài khoản được cấp. Khi bật lại mã, dùng câu:

> Mở https://veilguard.pages.dev/chat, gửi tin nhắn đầu tiên. Khi hiện ô **“Mã truy cập demo”**, nhập mã: `____________` (mã do người tổ chức điền; chỉ cần nhập một lần cho mỗi tab).

## Định dạng file

| | Định dạng |
|---|---|
| Đưa vào | PDF (kể cả bản scan) · ảnh `.png` `.jpg` `.webp` · Word `.docx` · Excel `.xlsx` · PowerPoint `.pptx` · `.txt` `.md` `.csv` `.tsv` `.json` `.log` `.xml` (UTF-8 hoặc UTF-16) · tối đa 20 MB |
| Xuất ra (trang Ẩn danh) | `.docx` · `.pdf` · `.txt` · `.md`; file bảng thêm `.xlsx` · `.csv`. Mặc định là định dạng của file gốc |
| Bị chặn | scan hoặc ảnh không đọc được chữ, file có mật khẩu, `.doc` `.xls` `.ppt` đời cũ, Office chỉ có ảnh, file hỏng, định dạng khác |

- Word đọc cả đầu trang, chân trang, chú thích, nhận xét, hộp chữ. Excel đọc mọi sheet (kể cả sheet ẩn), ngày tháng đổi về `dd/mm/yyyy`.
- Xuất Word từ Word **giữ định dạng gốc** (kiểu chữ, bảng, đầu trang) và bỏ metadata, nhận xét, chữ đã xoá, ảnh, liên kết, tên người sửa.
  File tạo ra được đọc lại và so với bản đã che; không khớp thì tạo file Word mới chỉ có chữ, và giao diện nói rõ.
- Xuất PDF và Excel là file mới dựng từ bản đã che, không giữ bố cục gốc. Tên file tải về không lấy tên file gốc (hay chứa tên người).
- Giới hạn: ô Excel dạng số làm mất số 0 ở đầu (CCCD còn 11 số) thì rule không nhận ra, trừ khi ô có định dạng `000…`.

## Kịch bản demo 3 phút

File mẫu (dữ liệu giả) nằm ở `backend/fixtures/`. Chạy `make fixtures` nếu chưa có.

1. **Chặn và tự nhận diện.** Kéo `hop_dong_tin_dung.pdf` vào khung chat. File bị chặn lại, cửa sổ kiểm tra mở ra ngay. Tên và CCCD đã được tô màu, kèm biểu tượng lớp đã phát hiện ra chúng: 🤖 NER · 📏 rule · 🔁 lan truyền. Vài giây sau, 🧠 LLM phân tích xong ngữ cảnh và **bệnh án, thu nhập** sáng lên. Đây là những thứ regex không bao giờ bắt được.
2. **Vì sao cần AI.** Bấm tắt nút 🧠 LLM. Bệnh án và thu nhập chuyển sang đỏ, gắn nhãn **LỌT**, và cột "Bản AI sẽ nhận" hiện nguyên văn: đây là thứ sẽ bị gửi đi nếu không có lớp AI. Nút gửi bị khóa cho tới khi bật lại.
3. **Người dùng vẫn kiểm soát.** Bấm vào một mục để bỏ che, hoặc bôi đen một đoạn để che thêm. Cột bên phải luôn là đúng văn bản AI sẽ nhận.
4. **Vẫn nhờ AI được.** Bấm *Gửi bản đã ẩn danh*, rồi hỏi: "Tóm tắt hợp đồng, bên vay có rủi ro sức khỏe gì không?". AI chỉ thấy `[Customer_1]`, `[Health_1]`… Bấm 👁 để đổi các mã về giá trị thật, ngay trên máy bạn.
   Khỏi gõ tay: bấm *Mở tài liệu* (trên chip file) hoặc *Tài liệu đã ẩn danh* để mở bản đã che cạnh bản gốc, rồi bấm vào từ đã ẩn ở cột nào cũng được. **Mã** của nó (không phải giá trị thật) vào ngay ô chat, bấm bao nhiêu lần cũng được. Các mã trong câu trả lời cũng bấm được. Sau khi tải lại trang cần đính kèm lại file.
5. **Kiểm chứng.** Mở 🔍 *Payload gửi đi*: đúng JSON đã gửi ra ngoài, kèm kết quả đối chiếu "không có giá trị thật nào". Hỏi tiếp bằng tên thật, ví dụ "Nguyễn Văn Anh bị viêm gan B thì sao?": server vẫn tự che. Thử thêm `scan_giay_xac_nhan.pdf` (bản scan, đọc bằng OCR ngay trên máy) và `scan_khong_doc_duoc.pdf`: file bị chặn vì không đọc được nội dung.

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
- **Fail closed:** scan không đọc được, PDF có mật khẩu, file hỏng, hoặc lỗi khi nhận diện → chặn file. LLM quá giờ → trả kết quả `fast` kèm cảnh báo, không bao giờ khai là `deep`.
- Server tự che cả câu gõ tay, không tin client. Trước khi "gửi ra ngoài" còn một **chốt chặn** dò lại payload; nếu còn giá trị thật thì chặn tin nhắn (HTTP 422).
- `logs/audit.jsonl` chỉ ghi nhãn, số lượng, lớp phát hiện và thời gian, không ghi giá trị.
- Test: `make test` (75 test, có leak test cho mọi nhãn, cần GPU) · `make test-fast` (không cần GPU) · `backend/scripts/ui_smoke.py` (Chrome chạy hết kịch bản demo).

## Giới hạn hiện tại

- OCR (Tesseract, chạy trên máy) đọc chữ in, không đọc chữ viết tay; có thể sai dấu, nên giao diện luôn nhắc so với bản gốc. Chi tiết: `docs/step-7-ocr.md`.
- Deep scan khoảng 2,8 giây cho mỗi 2 trang (profile `fast`). GPU chỉ xử lý một yêu cầu tại một thời điểm, nhiều người dùng cùng lúc sẽ phải xếp hàng.
- Vault và lịch sử chat nằm trong RAM của một process: mất khi khởi động lại, chưa có TTL hay đăng nhập.
- Lịch sử chat phía trình duyệt (kể cả bản có dữ liệu thật để bật 👁) lưu trong `localStorage` của chính máy người dùng.
- Chưa có Dockerfile hay HTTPS. Xem phần "Deploy" trong `docs/README.md`.
