"""Scans and photos: read on this machine, numbers repaired, what cannot be read is left out and said so."""
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app import ocr, rules
from app.docs import extract
from app.pdf import Pages, PdfError, use_ocr

FX = Path(__file__).resolve().parents[1] / "fixtures"


def read(name):
    return extract(name, (FX / name).read_bytes())


def test_scanned_pdf_every_coding_tilt_turn_and_stamp():
    pages = read("scan_giay_xac_nhan.pdf")
    for s in ("Nguyễn Thị Thu Trang", "001192004417", "0912 887 340", "trang.nguyen@vidu.vn", "viêm gan B", "Trần Quốc Toản"):
        assert s in pages[0], s  # the page has a text stamp: it must not pass for the text of the page
    assert "Phạm Hồng Nhung" in pages[1] and "036088001123" in pages[1]  # JPEG 2000, tilted 4 degrees
    assert "0987 110 254" in pages[2]  # fax coding, turned 90 degrees
    assert "1, 2, 3" in pages.notes[0] and len(pages.notes) == 1


def test_phone_photo():
    pages = read("anh_chup.jpg")
    found = {e.label for e in rules.detect(pages[0])}
    assert {"IdentityNumber", "Phone", "Email"} <= found and pages.notes


def test_born_digital_pages_are_not_touched():
    pages = read("hop_dong_tin_dung.pdf")
    assert pages.notes == [] and "NGUYỄN VĂN ANH" in pages[0]


@pytest.mark.parametrize("raw,fixed", [
    ("O372 665 190", "0372 665 190"), ("007 100099845", "007100099845"), ("O9I2.345.678, l", "0912.345.678, l"),
    ("CCCD 001 O90012 345.", "CCCD 001090012345."), ("§.720.000", "8.720.000"), ("x.pm(@hey.com", "x.pm@hey.com"),
    ("B1234567", "B1234567"), ("Il o O", "Il o O"), ("lO ngày", "lO ngày"), ("Sĩ;2008;0§66709451;tay", "Sĩ;2008;0866709451;tay"), ("|0912345678|", "|0912345678|"), ("0912 345 678 001090012345", "0912 345 678 001090012345"),
])
def test_fix(raw, fixed):
    assert ocr.fix(raw) == fixed


def test_unreadable_pages_are_left_out_and_reported():
    pages = use_ocr(Pages(["", "", "x" * 30, ""]), {0: ("chữ rõ ràng đủ dài", 92, True), 1: ("rác ; ,", 40, True), 3: ("", 0, False)})
    assert list(pages) == ["chữ rõ ràng đủ dài", "", "x" * 30, ""]
    assert any("Trang 2 không đọc được" in n for n in pages.notes) and not any("4" in n for n in pages.notes)
    with pytest.raises(PdfError, match="không đọc được chữ"):
        use_ocr(Pages([""]), {0: ("rác", 40, True)})


def test_bad_images_are_blocked():
    for data in (b"\x89PNG\r\n\x1a\n" + b"x" * 50, b"\xff\xd8\xff" + b"x" * 50):
        with pytest.raises(PdfError):
            extract("a.png", data)
    assert ocr.read(Image.fromarray(np.full((300, 300), 255, np.uint8))) == ("", 0)
