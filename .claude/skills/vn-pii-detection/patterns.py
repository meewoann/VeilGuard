"""Rules layer (safety net + validator) for VeilGuard's AI-first PII pipeline.

Verified with `python3 patterns.py`. Copy into app/rules.py. Pure stdlib.
The AI layers (NER, local LLM) are the primary detectors; see SKILL.md.
"""
import re
from dataclasses import dataclass

UP = "A-ZÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ"
LO = "a-zàáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ"
WORD = f"[{UP}][{LO}]+"

# Common Vietnamese surnames (covers ~99% of the population).
SURNAMES = (
    "Nguyễn|Trần|Lê|Phạm|Hoàng|Huỳnh|Phan|Vũ|Võ|Đặng|Bùi|Đỗ|Hồ|Ngô|Dương|Lý|Đào|Đoàn|"
    "Vương|Trịnh|Trương|Lâm|Mai|Tô|Hà|Tạ|Chu|Cao|Lương|Đinh|Quách|Thái|La|Lưu|Kiều|Tăng|"
    "Châu|Phùng|Doãn|Từ|Triệu|Nghiêm|Âu|Hứa|Khúc|Mạc|Lã|Thân|Tôn|Diệp|Giang|Kim|Lạc|Lò|Quan|Tiêu"
)

# Capitalized phrases that start with a surname but are places/streets/orgs.
# A name match that *starts with* one of these is dropped.
# ponytail: static list, misses unseen places; add a gazetteer of 63 provinces + major streets if FP rate matters.
NAME_STOPLIST = (
    "Hà Nội", "Hồ Chí Minh", "Hà Giang", "Hà Nam", "Hà Tĩnh", "Cao Bằng", "Lâm Đồng",
    "Lê Lợi", "Trần Hưng Đạo", "Lê Duẩn", "Nguyễn Huệ", "Lý Thường Kiệt", "Phan Đình Phùng",
    "Kim Mã", "Giang Văn Minh", "Mai Dịch",
)

# (label, regex, priority). If the regex has a group 1, that group is the entity span.
# Higher priority wins on overlap; ties go to the longer span.
PATTERNS = [
    ("Email", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", 90),
    # CCCD: 12 digits = province(3, starts 0) + gender/century(0-3) + yy(2) + 6 random
    ("IdentityNumber", r"(?<!\d)0\d{2}[0-3]\d{8}(?!\d)", 80),
    # CMND (old, 9 digits) and passport: too ambiguous alone, require a keyword anchor
    ("IdentityNumber", r"(?i)(?:CMND|chứng minh nhân dân)(?:\s*số)?\s*[:：]?\s*(\d{9})(?!\d)", 85),
    ("IdentityNumber", r"(?i)(?:hộ chiếu|passport)(?:\s*số)?\s*[:：]?\s*([A-Z]\d{7,8})\b", 85),
    ("Phone", r"(?<![\d+])(?:\+?84|0)[35789]\d(?:[ .-]?\d){7}(?!\d)", 70),
    ("TaxCode", r"(?i)(?:MST|mã số thuế)\s*[:：]?\s*(\d{10}(?:-\d{3})?)(?!\d)", 75),
    ("BankAccount", r"(?i)(?:STK|số tài khoản|tài khoản số)\s*[:：]?\s*(\d[\d ]{6,18}\d)", 75),
    ("DateOfBirth", r"(?i)(?:ngày sinh|sinh ngày|DOB)\s*[:：]?\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{4})", 75),
    # Address: anchored on a label, runs to end of line
    ("Address", r"(?i)(?:địa chỉ|thường trú|tạm trú|nơi ở hiện tại|chỗ ở)\s*[:：]\s*([^\n]{5,150})", 60),
    ("Customer", rf"(?<![{UP}{LO}])(?:{SURNAMES})(?:[ \t]+{WORD}){{1,3}}", 50),
]
COMPILED = [(label, re.compile(p), prio) for label, p, prio in PATTERNS]


@dataclass(frozen=True)
class Entity:
    label: str
    text: str
    start: int
    end: int
    source: str = "rule"


def detect(text: str) -> list[Entity]:
    found = []
    for label, rx, prio in COMPILED:
        for m in rx.finditer(text):
            s, e = (m.start(1), m.end(1)) if rx.groups and m.group(1) is not None else m.span()
            value = text[s:e].rstrip(" ,.;")
            e = s + len(value)
            if label == "Customer" and value.startswith(NAME_STOPLIST):
                continue
            found.append((prio, e - s, Entity(label, value, s, e)))
    # Overlap resolution: best first, drop anything overlapping an accepted span.
    found.sort(key=lambda x: (-x[0], -x[1]))
    accepted: list[Entity] = []
    for _, _, ent in found:
        if all(ent.end <= a.start or ent.start >= a.end for a in accepted):
            accepted.append(ent)
    return sorted(accepted, key=lambda e: e.start)


if __name__ == "__main__":
    sample = (
        "HỢP ĐỒNG TÍN DỤNG\n"
        "Họ và tên: Nguyễn Văn Anh, ngày sinh: 12/03/1990. Số CCCD: 001090012345\n"
        "Địa chỉ: Số 12 ngõ 34 Kim Mã, Ba Đình, Hà Nội\n"
        "SĐT 0912 345 678 hoặc +84987654321. Email: anh.nguyen@gmail.com\n"
        "STK: 0123 4567 8910 tại Vietcombank. MST: 0101234567-001. CMND số 012345678\n"
        "Người liên hệ: Trần Thị Bích Ngọc, hộ chiếu: B1234567\n"
        "Tổng tiền 1234567890 VND. Ký tại Hà Nội, đường Lê Lợi.\n"
    )
    ents = detect(sample)
    for e in ents:
        print(f"{e.label:15} {e.text!r}")
    got = {e.text: e.label for e in ents}
    expect = {
        "Nguyễn Văn Anh": "Customer", "Trần Thị Bích Ngọc": "Customer",
        "001090012345": "IdentityNumber", "012345678": "IdentityNumber", "B1234567": "IdentityNumber",
        "0912 345 678": "Phone", "+84987654321": "Phone", "anh.nguyen@gmail.com": "Email",
        "0123 4567 8910": "BankAccount", "0101234567-001": "TaxCode", "12/03/1990": "DateOfBirth",
        "Số 12 ngõ 34 Kim Mã, Ba Đình, Hà Nội": "Address",
    }
    for text, label in expect.items():
        assert got.get(text) == label, (text, label, got.get(text))
    for fp in ("1234567890", "Hà Nội", "Lê Lợi", "Kim Mã"):
        assert fp not in got, fp
    assert len(ents) == len(expect), "unexpected extra entities"
    print("ok")
