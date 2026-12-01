"""PDF -> NFC text per page. Any problem raises PdfError so the caller blocks the file (fail closed)."""
import re
import unicodedata

import pymupdf
from PIL import Image

from app import ocr

MAX_PAGES = 200
MIN_CHARS = 20     # a page with less text is a picture: read it with OCR
MIN_CHARS_IMG = 400  # with an image on it, this little text may be a stamp or signature over a scan
BATCH = 16         # pages drawn at a time


class PdfError(Exception):
    pass


class Pages(list):
    """Text per page, plus notes to show the user about how it was read."""
    def __init__(self, pages=(), notes=()):
        super().__init__(pages)
        self.notes = list(notes)


def clean(text: str) -> str:
    """NFC, every kind of space as a plain space, no invisible characters: they would hide a value from the detectors."""
    text = re.sub("[\u00a0\u2007\u202f]", " ", text)
    return unicodedata.normalize("NFC", re.sub("[\u00ad\u200b-\u200d\u2060\ufeff]", "", text))


def extract_text(data: bytes) -> Pages:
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
            pages = Pages(clean(p.get_text("text")) for p in doc)
            images = [bool(p.get_image_info()) if len(t.strip()) < MIN_CHARS_IMG else False for p, t in zip(doc, pages)]
            todo = [i for i, t in enumerate(pages) if len(t.strip()) < (MIN_CHARS_IMG if images[i] else MIN_CHARS)]
            got = []
            for at in range(0, len(todo), BATCH):
                got += ocr.read_all([_draw(doc[i]) for i in todo[at:at + BATCH]])
        except ocr.OcrError as e:
            raise PdfError(str(e))
        except Exception as e:
            raise PdfError(f"Lỗi khi trích xuất text ({type(e).__name__})")
    return use_ocr(pages, {i: (*r, images[i]) for i, r in zip(todo, got)})


def use_ocr(pages: Pages, got: dict[int, tuple[str, int, bool]]) -> Pages:
    """Put OCR results (text, confidence, page has an image) in place of the text layer where they say more. Nothing readable: blocked."""
    read, weak, lost = [], [], []
    for i, (text, conf, image) in got.items():
        text = clean(text)
        if not text.strip() or conf < ocr.MIN_CONF:
            if image or text.strip():
                lost.append(i + 1)
        elif len(text.strip()) > 2 * len(pages[i].strip()):
            pages[i] = text
            read.append(i + 1)
            if conf < ocr.WARN_CONF:
                weak.append(i + 1)
    if not any(p.strip() for p in pages):
        raise PdfError("Ảnh hoặc PDF scan không đọc được chữ (mờ, chữ viết tay hoặc không có chữ) nên bị chặn. Hãy scan lại rõ hơn")
    pages.notes = ocr.notes(read, weak, lost)
    return pages


def _draw(page) -> Image.Image:
    k = min(ocr.MAX_EDGE / max(page.rect.width, page.rect.height), 400 / 72)
    px = page.get_pixmap(matrix=pymupdf.Matrix(k, k), colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (px.width, px.height), px.samples)
