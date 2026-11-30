"""Word/Excel/PowerPoint/text readers: nothing the reader sees is lost, nothing is read twice, the rest is blocked."""
from pathlib import Path

import pytest

from app.docs import extract
from app.pdf import PdfError

FX = Path(__file__).resolve().parents[1] / "fixtures"


def text(name):
    return "\n\n".join(extract(name, (FX / name).read_bytes()))


def test_docx_every_visible_part_once():
    t = text("don_tro_cap.docx")
    for s in ("Đặng Thùy Linh, sinh ngày 09/08/1991", "CCCD: 031191004455", "0936 552 118 & email", "viêm khớp dạng thấp", "Địa chỉ\tSố 8 ngõ 15 phố Lò Đúc, phường Phạm Đình Hổ, Hà Nội\n",
              "Hồ sơ của Đặng Thùy Linh", "0912 004 455", "Nhớ gọi ông Đô"):
        assert t.count(s) == 1, s
    assert t.count("Đặng Thành Đô") == 1  # text box: Choice only, not Fallback too
    assert "Hoàng Văn Cũ" not in t and "bi-mat" not in t


def test_xlsx_numbers_look_like_what_people_see():
    t = text("bang_nhan_su.xlsx")
    for s in ("13/03/1990", "001090012346", "34088007789", "Nghiêm Văn Khải\t\t", "19.200.000 đồng", "gan nhiễm mỡ", "07/05/1990", "Phạm Thu Cúc"):
        assert s in t, s
    assert "phien am" not in t


def test_pptx_slides_in_order_with_notes():
    t = text("bao_cao.pptx")
    assert t.index("Cao Minh Trí") < t.index("Lý Hải Yến") < t.index("Trang cuối") < t.index("giấy khám")


def test_plain_text_encodings():
    assert "Phan Thị Sen" in text("ghi_chu.txt") and text("khach_hang.csv").startswith("ho_ten")


@pytest.mark.parametrize("name", ["khong_phai_office.zip", "bom.docx", "chi_co_anh.docx"])
def test_blocked_files(name):
    with pytest.raises(PdfError):
        text(name)


@pytest.mark.parametrize("name,data", [("a.doc", b"\xd0\xcf\x11\xe0xx"), ("a.txt", b"\xc3\x28"), ("a.png", b"abc"), ("a.docx", b"PK\x03\x04broken"), ("a.pdf", b"Nguyen")])
def test_blocked_bytes(name, data):
    with pytest.raises(PdfError):
        extract(name, data)


def test_names_do_not_cross_table_cells():
    from app import rules
    assert not [e for e in rules.detect("Lương\tGhi chú") if e.label == "Customer"]
