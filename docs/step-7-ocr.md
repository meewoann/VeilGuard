# Step 7: OCR, đọc được PDF scan và ảnh chụp

PDF scan trước đây bị chặn. Giờ chữ được đọc ngay trên máy (ảnh không rời máy), rồi đi qua đúng các lớp phát hiện như file thường.

## Cách làm

- **Tesseract 5** với model `tessdata_fast` tiếng Việt (531 KB, `frontend/assets/ocr/vie.traineddata`). Backend: `tesserocr`. Trình duyệt:
  `tesseract.js-core` (WASM, jsDelivr, khoá phiên bản), chỉ tải khi gặp trang scan đầu tiên, sau đó lấy từ cache. Hai bên dùng chung file model.
- `backend/app/ocr.py` ↔ `frontend/local/ocr.js` (port 1:1): cân sáng, chỉnh nghiêng từ 2° trở lên, thử 4 hướng xoay, sửa số đọc nhầm.
- `ocr-worker.js` + `ocr-pool.js`: tối đa 4 worker, mở theo tài liệu, xong hoặc Hủy là tắt hẳn để trả bộ nhớ.
- **Trang nào cần OCR:** dưới 20 ký tự; hoặc dưới 400 ký tự mà có ảnh (con dấu, chữ ký số đè lên bản scan). Chỉ thay lớp chữ khi OCR đọc
  được hơn gấp đôi.
- **Ảnh:** `.png` `.jpg` `.webp` (xoay theo EXIF).

## Fail closed

- Độ tin cậy dưới 65 → bỏ trang đó khỏi bản gửi và báo rõ trang nào; không đọc được trang nào → chặn file. Từ 65 đến dưới 80 → cảnh báo kiểm tra kỹ.
- Mọi file có OCR đều hiện dòng nhắc so với bản gốc.
- Số bị đọc nhầm (O→0, I/l→1, §→8), CCCD bị tách khúc, `(@` đều được sửa lại để rule còn bắt được.
- `leak_test.py` chạy cả bản scan: không giá trị nào, kể cả 6 chữ số liền nhau của một số, có trong `/api/chat`.

## Kết quả đo (`backend/scripts/eval_ocr.py --detect`, mỗi kiểu một lượt qua toàn bộ văn bản eval)

| Kiểu ảnh | Ký tự sai | Giá trị đọc đúng từng chữ | Bắt được (NER + rules), bản gốc có chữ: 149 |
|---|---|---|---|
| sạch | 0,8% | 218/238 | 143 |
| scan văn phòng | 0,8% | 222/238 | 142 |
| ảnh chụp | 1,2% | 224/238 | 144 |
| xoay 90/180/270° | 0,8% | 218/238 | 143 |

Phần hụt đều là tên người; số CCCD, điện thoại, tài khoản và email mà bản gốc bắt được thì OCR cũng bắt được. Trong đó "Anh Anh", "Anh Sơn" là do
cách so khớp của script, không phải lọt.

Trình duyệt (RTX 3060): PDF scan 3 trang từ lúc chọn file đến cửa sổ kiểm tra 1,8 giây, ảnh chụp 0,8 giây.

## Lỗi gặp và cách sửa

- **pdf.js làm sập GPU process của Chrome** (Linux, Vulkan) rồi Qwen chết theo: ảnh trên 2048 px khiến pdf.js dò cỡ canvas tối đa trên GPU.
  Ép canvas trong worker của pdf.js chạy bằng bộ nhớ thường.
- Mất GPU vì bất cứ lý do gì: lớp LLM được nạp lại một lần rồi chạy tiếp (thử bằng cách kill GPU process).

## Giới hạn

- Ảnh đo là ảnh **tự tạo** (chữ máy, 3 font), chưa đo trên bản scan thật. Chữ viết tay không đọc được.
- Dấu tiếng Việt đôi khi sai (á→ó, ì→i): tên người sai một dấu có thể lọt NER. Vì vậy luôn nhắc người dùng so bản gốc.
- Ảnh nằm trong Word/PowerPoint vẫn bị bỏ qua (không gửi đi), chưa OCR. TIFF và HEIC chưa hỗ trợ.
- Bảng nhiều cột đọc theo từng dòng ngang.
- Xuất Word/PDF từ bản scan là file mới chỉ có chữ, không giữ hình bản scan.
