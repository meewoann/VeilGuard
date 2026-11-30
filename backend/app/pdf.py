"""PDF -> NFC text per page. Any problem raises PdfError so the caller blocks the file (fail closed)."""
import re
import unicodedata

import pymupdf

MAX_PAGES = 200
MIN_CHARS_PER_PAGE = 20  # below this on average => probably a scan with no text layer


class PdfError(Exception):
    pass


def clean(text: str) -> str:
    """NFC, every kind of space as a plain space, no invisible characters: they would hide a value from the detectors."""
    text = re.sub("[\u00a0\u2007\u202f]", " ", text)
    return unicodedata.normalize("NFC", re.sub("[\u00ad\u200b-\u200d\u2060\ufeff]", "", text))


def extract_text(data: bytes) -> list[str]:
    if not data.startswith(b"%PDF-"):
        raise PdfError("Không phải file PDF")
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise PdfError(f"Không đọc được PDF ({type(e).__name__})")
    with doc:
        if doc.needs_pass:
            raise PdfError("PDF có mật khẩu, không thể kiểm tra nội dung")
        if doc.page_count == 0:
            raise PdfError("PDF không có trang nào")
        if doc.page_count > MAX_PAGES:
            raise PdfError(f"PDF quá dài (> {MAX_PAGES} trang)")
        try:
            pages = [clean(p.get_text("text")) for p in doc]
        except Exception as e:
            raise PdfError(f"Lỗi khi trích xuất text ({type(e).__name__})")
    if sum(len(p.strip()) for p in pages) < MIN_CHARS_PER_PAGE * len(pages):
        raise PdfError("PDF dạng ảnh scan (không có lớp text), chưa hỗ trợ OCR nên bị chặn")
    return pages
