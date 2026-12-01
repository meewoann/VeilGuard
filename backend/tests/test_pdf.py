import json
from pathlib import Path

import pytest

from app.pdf import PdfError, extract_text

FX = Path(__file__).parent.parent / "fixtures"


def read(name: str) -> bytes:
    return (FX / name).read_bytes()


def test_vietnamese_text_and_pages():
    pages = extract_text(read("hop_dong_tin_dung.pdf"))
    assert len(pages) == 2
    assert "NGUYỄN VĂN ANH" in pages[0] and "Khổng Thị Lan Hương" in pages[0]
    assert "Phạm Quốc Bảo" in pages[1]  # signature block lands on page 2


def test_output_is_nfc():
    import unicodedata
    text = "".join(extract_text(read("ho_so_nhan_su.pdf")))
    assert unicodedata.is_normalized("NFC", text)


@pytest.mark.parametrize("name", ["hop_dong_tin_dung.pdf", "ho_so_nhan_su.pdf", "bao_cao_khong_nhay_cam.pdf"])
def test_expected_entities_present_verbatim(name):
    """Gold data must match extracted text exactly, or step 2-3 evaluation is meaningless."""
    text = "\n".join(extract_text(read(name)))
    for ent in json.loads((FX / "expected.json").read_text())[name]:
        assert ent["text"] in text, ent


@pytest.mark.parametrize("data,reason", [
    (read("scan_khong_doc_duoc.pdf"), "scan không đọc được"),
    (read("protected.pdf"), "mật khẩu"),
    (b"just some text pretending to be a pdf", "Không phải file PDF"),
    (b"%PDF-1.7\n garbage garbage", "Không đọc được"),
    (b"", "Không phải file PDF"),
])
def test_blocked(data, reason):
    with pytest.raises(PdfError, match=reason):
        extract_text(data)
