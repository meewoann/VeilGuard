"""Generate fake Vietnamese test PDFs + expected.json. All people and numbers are FAKE.

Generated files are gitignored; tests/conftest.py rebuilds them at the start of every test run.
Manual run: .venv/bin/python backend/fixtures/make_fixtures.py
"""
import json
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
pdfmetrics.registerFont(TTFont("DejaVu", FONT))


def write_pdf(path: Path, lines: list[str]):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("DejaVu", 11)
    y = 800
    for line in lines:
        if y < 50:
            c.showPage(); c.setFont("DejaVu", 11); y = 800
        c.drawString(50, y, line)
        y -= 18
    c.save()


FILLER = [
    "Điều {n}. Các bên cam kết thực hiện đúng các nội dung đã thỏa thuận trong hợp đồng này.",
    "Mọi sửa đổi, bổ sung phải được lập thành văn bản và có chữ ký của các bên liên quan.",
    "Trường hợp phát sinh tranh chấp, các bên ưu tiên giải quyết bằng thương lượng, hòa giải.",
    "",
]

# ---------------------------------------------------------------- hợp đồng tín dụng
CONTRACT = [
    "HỢP ĐỒNG TÍN DỤNG SỐ 2026/HĐTD-0457",
    "Hôm nay tại chi nhánh Ngân hàng TMCP Sài Gòn Thương Tín, Hà Nội, chúng tôi gồm:",
    "",
    "BÊN VAY: NGUYỄN VĂN ANH, sinh ngày 12/03/1990",
    "CCCD số 001090012345 do Cục Cảnh sát QLHC về TTXH cấp ngày 05/06/2021.",
    "Địa chỉ thường trú: Số 12 ngõ 34 phố Kim Mã, phường Ngọc Khánh, quận Ba Đình, Hà Nội",
    "Điện thoại: 0912 345 678. Email: anh.nguyen90@gmail.com",
    "",
    "NGƯỜI BẢO LÃNH: bà Khổng Thị Lan Hương, sinh ngày 21/11/1992, vợ của bên vay.",
    "CCCD số 079192004567. Điện thoại: 0987654321.",
    "Làm việc tại Công ty TNHH Minh Phát, thu nhập 35.000.000 đồng/tháng.",
    "",
    "Điều 1. Số tiền vay: 1.200.000.000 đồng. Thời hạn vay: 120 tháng.",
    "Điều 2. Anh Anh cam kết trả nợ đúng hạn vào tài khoản số 0123 4567 8910",
    "mở tại Vietcombank chi nhánh Thành Công.",
    "Điều 3. Bên vay khai báo có tiền sử điều trị viêm gan B tại Bệnh viện Bạch Mai.",
    "Ngân hàng được quyền yêu cầu bổ sung hồ sơ sức khỏe khi cần thiết.",
    "",
]
for n in range(4, 14):
    CONTRACT += [FILLER[0].format(n=n)] + FILLER[1:]
CONTRACT += [  # lands on page 2
    "ĐẠI DIỆN CÁC BÊN KÝ TÊN",
    "Bên vay: Nguyễn Văn Anh. Liên hệ khẩn cấp: chị Hương, số 0987 654 321.",
    "Người bảo lãnh: Khổng Thị Lan Hương.",
    "Cán bộ tín dụng: Phạm Quốc Bảo, email bao.pq@sacombank-demo.vn",
]
CONTRACT_EXPECTED = [
    {"label": "Customer", "text": "NGUYỄN VĂN ANH"},
    {"label": "Customer", "text": "Nguyễn Văn Anh"},
    {"label": "Customer", "text": "Khổng Thị Lan Hương"},
    {"label": "Customer", "text": "Anh Anh", "note": "short reference; masking 'Anh' is enough"},
    {"label": "Customer", "text": "chị Hương", "note": "short reference; masking 'Hương' is enough"},
    {"label": "Customer", "text": "Phạm Quốc Bảo"},
    {"label": "DateOfBirth", "text": "12/03/1990"},
    {"label": "DateOfBirth", "text": "21/11/1992"},
    {"label": "IdentityNumber", "text": "001090012345"},
    {"label": "IdentityNumber", "text": "079192004567"},
    {"label": "Address", "text": "Số 12 ngõ 34 phố Kim Mã, phường Ngọc Khánh, quận Ba Đình, Hà Nội"},
    {"label": "Phone", "text": "0912 345 678"},
    {"label": "Phone", "text": "0987654321"},
    {"label": "Phone", "text": "0987 654 321"},
    {"label": "Email", "text": "anh.nguyen90@gmail.com"},
    {"label": "Email", "text": "bao.pq@sacombank-demo.vn"},
    {"label": "BankAccount", "text": "0123 4567 8910"},
    {"label": "Income", "text": "35.000.000 đồng/tháng"},
    {"label": "Health", "text": "viêm gan B"},
]

# ---------------------------------------------------------------- hồ sơ nhân sự
HR = [
    "HỒ SƠ NHÂN SỰ - PHÒNG KẾ TOÁN",
    "",
    "Họ và tên: Lò Văn Sơn",
    "Ngày sinh: 03/07/1988          Giới tính: Nam",
    "Số CCCD: 014088007788",
    "Mã số thuế cá nhân: MST 8012345678",
    "Email cá nhân: son.lovan@yahoo.com",
    "Nơi ở hiện tại: Tổ 5, thôn Bản Phủ, xã Thanh Minh, TP Điện Biên Phủ",
    "",
    "Vị trí: Kế toán tổng hợp. Lương cơ bản 28.500.000 đồng/tháng.",
    "Ghi chú sức khỏe: nhân viên đang điều trị tăng huyết áp, hạn chế làm thêm giờ.",
    "Người quản lý trực tiếp: ông Trịnh Đức Thắng.",
    "Anh Sơn đã hoàn thành thử việc ngày 01/09/2025.",
]
HR_EXPECTED = [
    {"label": "Customer", "text": "Lò Văn Sơn"},
    {"label": "Customer", "text": "Trịnh Đức Thắng"},
    {"label": "Customer", "text": "Anh Sơn", "note": "short reference; masking 'Sơn' is enough"},
    {"label": "DateOfBirth", "text": "03/07/1988"},
    {"label": "IdentityNumber", "text": "014088007788"},
    {"label": "TaxCode", "text": "8012345678"},
    {"label": "Email", "text": "son.lovan@yahoo.com"},
    {"label": "Address", "text": "Tổ 5, thôn Bản Phủ, xã Thanh Minh, TP Điện Biên Phủ"},
    {"label": "Income", "text": "28.500.000 đồng/tháng"},
    {"label": "Health", "text": "tăng huyết áp"},
]

# ---------------------------------------------------------------- không nhạy cảm (bẫy false positive)
REPORT = [
    "BÁO CÁO KẾT QUẢ KINH DOANH QUÝ III/2026",
    "",
    "Công ty Cổ phần Thương mại Hà Nội đạt doanh thu 1234567890 đồng trong quý.",
    "Cửa hàng số 1 Lê Lợi, TP Huế và chi nhánh đường Trần Hưng Đạo tăng trưởng 12%.",
    "Hóa đơn số 0001234 và 0005678 đã được đối soát với Vietcombank.",
    "Chương trình khám sức khỏe định kỳ phối hợp với Bệnh viện Bạch Mai.",
    "Kế hoạch quý IV: mở rộng thị trường Đà Nẵng, Cần Thơ và Hải Phòng.",
    "Tổng số lao động: 245 người. Chi phí vận hành giảm 3,5% so với cùng kỳ.",
]


def scan_pdf(path: Path):
    """Page that is only a raster image (simulated scan, no text layer)."""
    img = Image.new("RGB", (1240, 400), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT, 36)
    d.text((40, 60), "Họ và tên: Nguyễn Văn Anh", fill="black", font=font)
    d.text((40, 140), "Số CCCD: 001090012345", fill="black", font=font)
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawImage(ImageReader(img), 40, 600, width=515, height=166)
    c.save()


def protected_pdf(path: Path):
    tmp = OUT / "_tmp.pdf"
    write_pdf(tmp, ["Tài liệu mật: Nguyễn Văn Anh, CCCD 001090012345"])
    doc = pymupdf.open(tmp)
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    doc.close()
    tmp.unlink()


def build():
    write_pdf(OUT / "hop_dong_tin_dung.pdf", CONTRACT)
    write_pdf(OUT / "ho_so_nhan_su.pdf", HR)
    write_pdf(OUT / "bao_cao_khong_nhay_cam.pdf", REPORT)
    scan_pdf(OUT / "scan_gia_lap.pdf")
    protected_pdf(OUT / "protected.pdf")
    expected = {
        "hop_dong_tin_dung.pdf": CONTRACT_EXPECTED,
        "ho_so_nhan_su.pdf": HR_EXPECTED,
        "bao_cao_khong_nhay_cam.pdf": [],
    }
    (OUT / "expected.json").write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    build()
    for p in sorted(OUT.glob("*.pdf")):
        print(f"{p.name:30} {p.stat().st_size:>7} bytes")
