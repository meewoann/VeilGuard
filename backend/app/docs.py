"""Any supported file -> NFC text per page/sheet/slide. PDF goes to pdf.py; Word, Excel, PowerPoint and plain-text files are
read here with the standard library. Any problem raises PdfError so the caller blocks the file (fail closed).
Port of frontend/local/docs.js: same text for the same file (frontend/tests/docs.test.mjs)."""
import io
import re
import zipfile
from datetime import date, datetime, timedelta
from xml.etree import ElementTree as ET

from app import ocr
from app.pdf import Pages, PdfError, clean, use_ocr
from app.pdf import extract_text as extract_pdf

TEXT_EXT = {"txt", "md", "csv", "tsv", "json", "log", "xml"}
MAX_CHARS = 1_000_000
MAX_UNZIPPED = 100 * 2**20  # bytes over all parts we read: a zip bomb is refused before it is inflated
SUPPORTED = "PDF, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), ảnh (.png .jpg .webp), văn bản (.txt .md .csv .tsv .json .log .xml)"


def extract(name: str, data: bytes) -> Pages:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if data.startswith(b"%PDF-") or ext == "pdf":
        return extract_pdf(data)
    if data.startswith((b"\x89PNG\r\n", b"\xff\xd8\xff")) or data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        try:
            return use_ocr(Pages([""]), {0: (*ocr.read_all([ocr.open_image(data)])[0], True)})
        except ocr.OcrError as e:
            raise PdfError(str(e))
    if data.startswith(b"PK\x03\x04"):
        pages = _office(data)
    elif data.startswith(b"\xd0\xcf\x11\xe0"):
        raise PdfError("File Office đời cũ (.doc, .xls, .ppt) hoặc có mật khẩu: hãy lưu lại thành .docx, .xlsx, .pptx không mật khẩu")
    elif ext in TEXT_EXT:
        pages = [_plain(data)]
    else:
        raise PdfError(f"Chưa hỗ trợ loại file này. Hỗ trợ: {SUPPORTED}")
    pages = Pages(clean(p) for p in pages)
    if not any(p.strip() for p in pages):
        raise PdfError("Không đọc được chữ nào trong file (có thể chỉ chứa ảnh), nên bị chặn")
    if sum(map(len, pages)) > MAX_CHARS:
        raise PdfError(f"Tài liệu quá dài (> {MAX_CHARS} ký tự)")
    return pages


def _plain(data: bytes) -> str:
    enc = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        text = data.decode(enc)
    except UnicodeDecodeError:
        raise PdfError("File văn bản không phải UTF-8: hãy lưu lại với mã hóa UTF-8")
    if "\0" in text:
        raise PdfError("File không phải văn bản thuần")
    return text.replace("\r\n", "\n").replace("\r", "\n")


# ------------------------------------------------------------------------------------------------ OOXML (zip + XML)
class _Zip:
    def __init__(self, data: bytes):
        try:
            self.z = zipfile.ZipFile(io.BytesIO(data))
        except (zipfile.BadZipFile, ValueError) as e:
            raise PdfError(f"Không đọc được file ({type(e).__name__})")
        self.names = set(self.z.namelist())
        self.left = MAX_UNZIPPED

    def xml(self, name: str) -> ET.Element:
        info = self.z.getinfo(name)
        if info.flag_bits & 1:
            raise PdfError("File có mật khẩu, không thể kiểm tra nội dung")
        self.left -= info.file_size
        if self.left < 0:
            raise PdfError("File giải nén ra quá lớn")
        with self.z.open(info) as f:
            raw = f.read(info.file_size + 1)
        if len(raw) > info.file_size or b"<!DOCTYPE" in raw:
            raise PdfError("File Office không hợp lệ")
        return ET.fromstring(raw)

    def list(self, rx: str) -> list[str]:
        """Parts matching rx, ordered by the number in their name."""
        found = [(int(m.group(1) or 0), n) for n in self.names if (m := re.fullmatch(rx, n))]
        return [n for _, n in sorted(found)]


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _attr(el, name: str, default=None):
    return next((v for k, v in el.attrib.items() if _local(k) == name), default)


def _office(data: bytes) -> list[str]:
    z = _Zip(data)
    try:
        if "word/document.xml" in z.names:
            return _docx(z)
        if "xl/workbook.xml" in z.names:
            return _xlsx(z)
        if "ppt/presentation.xml" in z.names:
            return _pptx(z)
    except PdfError:
        raise
    except Exception as e:  # malformed XML, missing part, bad CRC…
        raise PdfError(f"Không đọc được file ({type(e).__name__})")
    raise PdfError(f"Chưa hỗ trợ loại file này. Hỗ trợ: {SUPPORTED}")


# text that is not part of what the reader sees, or appears twice
SKIP = {"moveFrom", "delText", "instrText", "delInstrText", "Fallback", "rPh", "pPr", "rPr", "tblPr", "sdtPr"}


def _flow(root: ET.Element) -> list[str]:
    """Text of a Word/PowerPoint part, split at page breaks: one line per paragraph, table rows as tab-separated cells."""
    out: list[str] = []

    def trim(chars: str):
        while out and (cut := out[-1].rstrip(chars)) != out[-1]:
            if cut:
                out[-1] = cut
            else:
                out.pop()

    def walk(el, cell):
        tag = _local(el.tag)
        if tag in SKIP:
            return
        if tag == "t":
            out.append(el.text or "")
        elif tag == "tab":
            out.append("\t")
        elif tag == "noBreakHyphen":
            out.append("-")
        elif tag == "lastRenderedPageBreak" or tag == "br" and _attr(el, "type") == "page":
            out.append(" " if cell else "\f")
        elif tag in ("br", "cr"):
            out.append(" " if cell else "\n")
        else:
            for c in el:
                walk(c, cell or tag == "tc")
        if tag == "p":
            out.append(" " if cell else "\n")
        elif tag == "tc":
            trim(" ")
            out.append("\t")
        elif tag == "tr":
            trim("\t")
            out.append("\n")

    walk(root, False)
    return "".join(out).split("\f")


def _docx(z: _Zip) -> list[str]:
    pages = _flow(z.xml("word/document.xml"))
    for rx in (r"word/header(\d*)\.xml", r"word/footer(\d*)\.xml", r"word/footnotes(\d*)\.xml", r"word/endnotes(\d*)\.xml",
               r"word/comments(\d*)\.xml"):
        for n in z.list(rx):
            pages += ["".join(_flow(z.xml(n)))]
    return _drop_empty(pages)


def _pptx(z: _Zip) -> list[str]:
    pages = []
    for n in z.list(r"ppt/slides/slide(\d+)\.xml"):
        pages.append("".join(_flow(z.xml(n))))
    for n in z.list(r"ppt/notesSlides/notesSlide(\d+)\.xml"):
        pages.append("".join(_flow(z.xml(n))))
    return _drop_empty(pages)


def _drop_empty(pages: list[str]) -> list[str]:
    return [p for p in pages if p.strip()]


_DATE_IDS = {14, 15, 16, 17, 22, 27, 30, 36, 50, 57}


def _xlsx(z: _Zip) -> list[str]:
    shared = []
    if "xl/sharedStrings.xml" in z.names:
        shared = [_string(si) for si in z.xml("xl/sharedStrings.xml") if _local(si.tag) == "si"]
    formats = _formats(z) if "xl/styles.xml" in z.names else []
    wb = z.xml("xl/workbook.xml")
    epoch = 1904 if any(_attr(e, "date1904") in ("1", "true") for e in wb.iter() if _local(e.tag) == "workbookPr") else 1900
    return _drop_empty([_sheet(z.xml(n), shared, formats, epoch) for n in z.list(r"xl/worksheets/sheet(\d+)\.xml")])


def _string(si) -> str:
    """Rich text: every <t> except the phonetic hints (<rPh>)."""
    if _local(si.tag) == "t":
        return si.text or ""
    return "".join(_string(c) for c in si if _local(c.tag) not in SKIP)


def _formats(z: _Zip) -> list[str]:
    """Per cell style: "date", "000…" (a zero-padded number) or ""."""
    root = z.xml("xl/styles.xml")
    codes = {int(_attr(e, "numFmtId")): _attr(e, "formatCode", "") for e in root.iter() if _local(e.tag) == "numFmt"}
    out = []
    for xfs in root:
        if _local(xfs.tag) != "cellXfs":
            continue
        for xf in xfs:
            i = int(_attr(xf, "numFmtId", "0"))
            code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", codes.get(i, "")).lower()
            out.append("date" if i in _DATE_IDS or re.search(r"[dy]", code) else code if re.fullmatch(r"0{2,}", code) else "")
    return out


def _sheet(root, shared, formats, epoch) -> str:
    rows = []
    for row in root.iter():
        if _local(row.tag) != "row":
            continue
        cells, col = [], 0
        for c in row:
            if _local(c.tag) != "c":
                continue
            ref = re.match(r"[A-Z]+", _attr(c, "r", ""))
            at = _column(ref.group()) if ref else col
            cells += [""] * min(at - len(cells), 16384)
            cells.append(_cell(c, shared, formats, epoch))
            col = at + 1
        rows.append("\t".join(cells).rstrip("\t"))
    return "\n".join(rows).rstrip("\n") + "\n"


def _column(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _cell(c, shared, formats, epoch) -> str:
    kind = _attr(c, "t", "n")
    if kind == "inlineStr":
        text = "".join(_string(e) for e in c if _local(e.tag) == "is")
    else:
        text = next((e.text or "" for e in c if _local(e.tag) == "v"), "")
        if kind == "s" and text:
            text = shared[int(text)]
        elif kind == "b":
            text = "TRUE" if text == "1" else "FALSE"
        elif kind == "n" and text:
            style = int(_attr(c, "s", "0"))
            text = _number(text, formats[style] if style < len(formats) else "", epoch)
    return re.sub(r"[\t\r\n]+", " ", text)


def _number(raw: str, fmt: str, epoch: int) -> str:
    """Dates as dd/mm/yyyy and zero-padded numbers as displayed: otherwise no detector could recognise them."""
    if fmt == "date" and re.fullmatch(r"\d+(\.\d+)?", raw) and 1 <= float(raw) < 2958466:
        days = int(float(raw))
        base = date(1904, 1, 1) if epoch == 1904 else date(1899, 12, 30)
        return (datetime.combine(base, datetime.min.time()) + timedelta(days=days)).strftime("%d/%m/%Y")
    if fmt and fmt != "date" and raw.isdigit():
        return raw.zfill(len(fmt))
    if re.fullmatch(r"-?\d+(\.\d+)?[eE][+-]?\d+", raw) and float(raw) == int(float(raw)):
        return str(int(float(raw)))  # 9.123E11 -> the digits a reader sees
    return raw
