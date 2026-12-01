"""Generate fake Vietnamese test PDFs + expected.json. All people and numbers are FAKE.

Generated files are gitignored; tests/conftest.py rebuilds them at the start of every test run.
Manual run: .venv/bin/python backend/fixtures/make_fixtures.py
"""
import io
import json
import sys
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).parent))
import make_office  # noqa: E402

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


# ---------------------------------------------------------------- hold-out set (never used to tune prompts/settings)
MEDICAL = [
    "PHIẾU KHÁM BỆNH - KHOA NỘI TỔNG HỢP",
    "Bệnh viện Đa khoa tỉnh Bình Dương",
    "",
    "Bệnh nhân: ĐỖ THỊ HẠNH          Giới tính: Nữ",
    "Ngày sinh: 08/02/1975",
    "Số CCCD: 074175003311",
    "Điện thoại liên hệ: 0389 112 233",
    "Thường trú: Số 45 hẻm 12 đường Nguyễn Trãi, phường Phú Cường, TP Thủ Dầu Một",
    "",
    "Lý do khám: đau vùng thắt lưng kéo dài.",
    "Chẩn đoán: sỏi thận hai bên, kèm theo đái tháo đường type 2.",
    "Tiền sử: dị ứng penicillin.",
    "Người nhà liên hệ: con trai Lưu Minh Tâm, email tam.luu88@outlook.com",
    "Bác sĩ điều trị: Vương Minh Khôi",
    "Chị Hạnh được hẹn tái khám sau 2 tuần.",
]
MEDICAL_EXPECTED = [
    {"label": "Customer", "text": "ĐỖ THỊ HẠNH"},
    {"label": "Customer", "text": "Lưu Minh Tâm"},
    {"label": "Customer", "text": "Vương Minh Khôi"},
    {"label": "Customer", "text": "Chị Hạnh", "note": "short reference; masking 'Hạnh' is enough"},
    {"label": "DateOfBirth", "text": "08/02/1975"},
    {"label": "IdentityNumber", "text": "074175003311"},
    {"label": "Phone", "text": "0389 112 233"},
    {"label": "Address", "text": "Số 45 hẻm 12 đường Nguyễn Trãi, phường Phú Cường, TP Thủ Dầu Một"},
    {"label": "Health", "text": "sỏi thận"},
    {"label": "Health", "text": "đái tháo đường"},
    {"label": "Health", "text": "dị ứng penicillin"},
    {"label": "Email", "text": "tam.luu88@outlook.com"},
]
TRANSFER = [
    "ỦY NHIỆM CHI",
    "Ngày lập: 30/10/2026",
    "",
    "Đơn vị trả tiền: Công ty TNHH Thiết bị Ánh Dương",
    "Tài khoản số: 1903 5566 7788 99 tại Techcombank",
    "Người lập phiếu: Hà Thu Trang, SĐT 0703 456 789",
    "",
    "Người thụ hưởng: TRẦN QUỐC VIỆT",
    "CMND số 025678901",
    "Số tài khoản: 0451 0002 34567 tại Vietcombank",
    "Số tiền: 18.200.000 đồng",
    "Nội dung: chuyển lương tháng 10/2026 cho anh Việt, lương thực nhận 18.200.000 đồng/tháng.",
    "Liên hệ đối soát: ketoan@anhduong-demo.vn",
]
TRANSFER_EXPECTED = [
    {"label": "Customer", "text": "Hà Thu Trang"},
    {"label": "Customer", "text": "TRẦN QUỐC VIỆT"},
    {"label": "Customer", "text": "anh Việt", "note": "short reference; masking 'Việt' is enough"},
    {"label": "Phone", "text": "0703 456 789"},
    {"label": "IdentityNumber", "text": "025678901"},
    {"label": "BankAccount", "text": "0451 0002 34567"},
    {"label": "Income", "text": "18.200.000 đồng/tháng"},
]
# Not gold on purpose: the company account and the company email are business data, not personal PII.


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


def scanned(lines: list[str], angle: float = 1, light: bool = False, dpi: int = 200) -> Image.Image:
    """The lines on paper, as a scanner (or, light=True, a phone) sees them: tilted, grey, noisy, blurred."""
    img = Image.new("L", (int(8.27 * dpi), int(11.69 * dpi)), 255)
    d, font = ImageDraw.Draw(img), ImageFont.truetype(FONT, dpi // 6)
    for i, line in enumerate(lines):
        d.text((dpi // 2, dpi + i * dpi // 4), line, 0, font=font)
    img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=255).filter(ImageFilter.GaussianBlur(.7))
    a = np.asarray(img, np.float32) * .8 + 25 + np.random.default_rng(0).normal(0, 8, (img.height, img.width))
    if light:
        a *= np.linspace(1, .5, img.width)
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def images_pdf(path: Path, pages: list[tuple[Image.Image, str, str]]):
    """One picture per page, coded the way scanners do: JPEG | CCITT (fax, 1 bit) | JPEG2000, under an optional text stamp."""
    doc = pymupdf.open()
    for img, coding, stamp in pages:
        buf = io.BytesIO()
        if coding == "CCITT":
            img.point(lambda v: 255 * (v > 140)).convert("1").save(buf, "TIFF", compression="group4")
        else:
            img.save(buf, coding, **({"quality": 60} if coding == "JPEG" else {}))
        page = doc.new_page(width=img.width * .36, height=img.height * .36)
        if coding == "CCITT":  # keep the G4 stream: a page of a TIFF opened as PDF
            page.show_pdf_page(page.rect, pymupdf.open("pdf", pymupdf.open("tiff", buf.getvalue()).convert_to_pdf()))
        else:
            page.insert_image(page.rect, stream=buf.getvalue())
        if stamp:
            page.insert_text((40, page.rect.height - 22), stamp, fontsize=7)
    doc.save(path)


SCAN_CITIZEN = ["GIẤY XÁC NHẬN THÔNG TIN", "Họ và tên: Nguyễn Thị Thu Trang", "Số CCCD: 001192004417", "Điện thoại: 0912 887 340",
                "Email: trang.nguyen@vidu.vn", "Bệnh nhân được chẩn đoán viêm gan B mạn tính.", "Người xác nhận: ông Trần Quốc Toản"]
SCAN_SECOND = ["PHỤ LỤC", "Người liên hệ: bà Phạm Hồng Nhung", "Điện thoại: 0987 110 254", "Số CCCD: 036088001123"]


def scans():
    scan_pdf(OUT / "scan_gia_lap.pdf")
    images_pdf(OUT / "scan_giay_xac_nhan.pdf", [
        (scanned(SCAN_CITIZEN), "JPEG", "Digitally signed by VIDU CORP, 01/12/2026 10:22:31"),  # little text over a scan
        (scanned(SCAN_SECOND, angle=-4), "JPEG2000", ""),
        (scanned(SCAN_SECOND[:3], angle=.5).rotate(90, expand=True), "CCITT", ""),
    ])
    scanned(SCAN_CITIZEN, angle=3, light=True).save(OUT / "anh_chup.jpg", quality=70)
    noise = Image.fromarray(np.random.default_rng(0).integers(0, 255, (40, 30), dtype=np.uint8)).resize((1200, 1600), Image.BICUBIC)
    images_pdf(OUT / "scan_khong_doc_duoc.pdf", [(noise, "JPEG", "")])


def protected_pdf(path: Path):
    tmp = OUT / "_tmp.pdf"
    write_pdf(tmp, ["Tài liệu mật: Nguyễn Văn Anh, CCCD 001090012345"])
    doc = pymupdf.open(tmp)
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    doc.close()
    tmp.unlink()


def build():
    make_office.build(OUT)
    write_pdf(OUT / "hop_dong_tin_dung.pdf", CONTRACT)
    write_pdf(OUT / "ho_so_nhan_su.pdf", HR)
    write_pdf(OUT / "bao_cao_khong_nhay_cam.pdf", REPORT)
    scans()
    protected_pdf(OUT / "protected.pdf")
    expected = {
        "hop_dong_tin_dung.pdf": CONTRACT_EXPECTED,
        "ho_so_nhan_su.pdf": HR_EXPECTED,
        "bao_cao_khong_nhay_cam.pdf": [],
    }
    (OUT / "expected.json").write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n")
    write_pdf(OUT / "holdout_phieu_kham.pdf", MEDICAL)
    write_pdf(OUT / "holdout_uy_nhiem_chi.pdf", TRANSFER)
    holdout = {"holdout_phieu_kham.pdf": MEDICAL_EXPECTED, "holdout_uy_nhiem_chi.pdf": TRANSFER_EXPECTED}
    (OUT / "holdout_expected.json").write_text(json.dumps(holdout, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    build()
    for p in sorted(OUT.glob("*.pdf")):
        print(f"{p.name:30} {p.stat().st_size:>7} bytes")
