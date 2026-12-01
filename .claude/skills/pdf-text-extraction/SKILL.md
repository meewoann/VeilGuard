---
name: pdf-text-extraction
description: Extract text from uploaded PDFs for VeilGuard and generate fake Vietnamese test PDFs. Use when writing or debugging backend/app/pdf.py, the upload endpoint, fixture generation (backend/fixtures/make_fixtures.py), or when handling scanned/encrypted/corrupt PDFs.
---

# PDF text extraction (VeilGuard)

## Library

**PyMuPDF** (`pip install pymupdf`, import as `pymupdf`; the old `fitz` name is deprecated). It's fast, handles Vietnamese well, and reads from bytes (no temp files).

```python
import unicodedata, pymupdf

MAX_PAGES = 200
MIN_CHARS_PER_PAGE = 20   # below this on average => probably scanned

class PdfError(Exception): ...

def extract_text(data: bytes) -> list[str]:
    """Return NFC-normalized text per page. Raises PdfError -> caller blocks the file."""
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise PdfError(f"Không đọc được PDF: {e}")
    if doc.needs_pass:
        raise PdfError("PDF có mật khẩu, không thể kiểm tra")
    if doc.page_count > MAX_PAGES:
        raise PdfError(f"PDF quá dài (> {MAX_PAGES} trang)")
    pages = [unicodedata.normalize("NFC", p.get_text("text")) for p in doc]
    if sum(len(p.strip()) for p in pages) < MIN_CHARS_PER_PAGE * len(pages):
        raise PdfError("PDF dạng ảnh scan (không có lớp text), chưa hỗ trợ OCR")
    return pages
```

## Rules

- **Always NFC-normalize.** Some PDF generators emit decomposed diacritics (NFD: `e` + combining marks). The rules layer, the NER tokenizer and the LLM verbatim check all assume NFC; skipping this silently drops recall.
- **Fail closed.** Encrypted, unreadable, corrupt or oversized PDF → `PdfError` → API returns `{"blocked": true, "reason": ...}`. Never pass the file through.
- Check `Content-Type`/magic bytes (`data[:5] == b"%PDF-"`) and cap upload size (e.g. 20 MB) at the endpoint before parsing.
- Keep page boundaries (list of pages) so the UI can show "trang 3" next to each finding.
- Pages without a text layer go through OCR (`app/ocr.py`, see `docs/step-7-ocr.md`). Unreadable pages are left out and reported; nothing readable → blocked.

## Generating fake test PDFs

reportlab is already installed. It needs a TTF font for Vietnamese diacritics; DejaVuSans is present on this machine:

```python
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(TTFont("DejaVu", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))

def write_pdf(path: str, lines: list[str]):
    c = canvas.Canvas(path, pagesize=A4)
    c.setFont("DejaVu", 11)
    y = 800
    for line in lines:
        if y < 50:
            c.showPage(); c.setFont("DejaVu", 11); y = 800
        c.drawString(50, y, line); y -= 18
    c.save()
```

Verified on this machine: text written this way round-trips through `pymupdf` with diacritics intact.

Fixture set to generate (all data **fake**):
- `hop_dong_tin_dung.pdf`: loan contract: names, CCCD, phone, address, bank account, salary.
- `ho_so_nhan_su.pdf`: HR record: name, date of birth, CCCD, email, tax code, address.
- `bao_cao_khong_nhay_cam.pdf`: no PII (false-positive check). Include tricky words: "Hà Nội", "Lê Lợi", invoice numbers, amounts like 1234567890.
- `scan_gia_lap.pdf`: page with only an image: read by OCR. `scan_khong_doc_duoc.pdf` must be blocked.

Write the expected entities for each fixture next to it (`backend/fixtures/expected.json`: `{file: [{"label":..., "text":...}]}`) so step 2 can measure precision/recall.
