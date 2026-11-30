"""Programmatic training documents: forms, tables, CSV rows, chat lines and distractor-heavy texts. Exact labels, no LLM; they
teach layouts the teacher rarely writes (tabs, |, CSV, short notes) and what is NOT personal (company data, amounts, places)."""
import random
import re

from distill import vocab as v

FILL = ["Các bên cam kết thực hiện đúng nội dung đã thỏa thuận.", "Văn bản được lập thành hai bản có giá trị như nhau.", "Kính đề nghị quý cơ quan xem xét giải quyết.",
        "Mọi thắc mắc xin liên hệ bộ phận tiếp nhận hồ sơ.", "Hồ sơ gồm có bản sao công chứng các giấy tờ liên quan.", "Biên bản kết thúc vào lúc 16 giờ 30 phút cùng ngày.", "Thời hạn thực hiện: 36 tháng kể từ ngày ký.",
        "Đề nghị bổ sung giấy tờ còn thiếu trước ngày 15 hằng tháng."]
DISTRACT = [lambda r: f"Số tiền vay: {r.randint(5, 900)}0.000.000 đồng, lãi suất {r.randint(6, 14)},{r.randint(0, 9)}%/năm.", lambda r: f"Công ty đạt doanh thu {r.randint(2, 900)} tỷ đồng trong năm 2025.",
            lambda r: f"Giá trị hợp đồng: {r.randint(10, 999)}.{r.randint(100, 999)}.000 đồng.", lambda r: f"Ký tại {r.choice(v.PROVINCE)}, ngày {r.randint(1, 28):02}/{r.randint(1, 12):02}/2026.", lambda r: f"Cửa hàng tại {r.randint(1, 300)} {r.choice(v.STREET)}, {r.choice(v.PROVINCE)} mở cửa 8h-21h.",
            lambda r: f"{r.choice(v.HOSP)} phối hợp với {r.choice(v.COMPANY)} tổ chức khám sức khỏe.", lambda r: f"Hóa đơn số {v.digits(r, 7)} đã đối soát với {r.choice(v.COMPANY)}.", lambda r: f"Học phí: {r.randint(5, 60)}.500.000 đồng/năm học, giá thuê phòng {r.randint(2, 9)}.000.000 đồng/tháng.",
            lambda r: f"Tuyển {r.choice(v.JOBS)}, mức lương {r.randint(8, 15)}-{r.randint(16, 30)} triệu.", lambda r: "Bảo hiểm chi trả cho các bệnh hiểm nghèo như ung thư, đột quỵ theo điều khoản.", lambda r: f"Phụ cấp {r.choice(['xăng xe', 'điện thoại', 'độc hại', 'chuyên cần', 'ăn trưa'])}: {r.randint(2, 30) * 50}.000 đồng.", lambda r: f"{r.choice(['Khấu trừ BHXH', 'Thuế TNCN', 'Tạm ứng', 'Đặt cọc', 'Phí dịch vụ', 'Tiền cọc', 'Viện phí tạm thu', 'Lệ phí hồ sơ'])}: {r.randint(2, 400) * 50_000:,} đồng.".replace(",", "."),
            lambda r: f"Thửa đất số {r.randint(1, 900)}, tờ bản đồ số {r.randint(1, 60)}, định giá {r.randint(1, 20)},{r.randint(1, 9)} tỷ đồng.", lambda r: f"Quyền lợi: {', '.join(r.sample(['đóng BHXH đầy đủ', 'bảo hiểm sức khỏe', 'thưởng lễ tết', 'khám sức khỏe định kỳ', 'du lịch hằng năm', 'lương tháng 13'], 3))}.",
            lambda r: f"Dải lương vị trí {r.choice(v.JOBS)}: {r.randint(10, 30)}-{r.randint(31, 80)} triệu.", lambda r: f"Thu nhập bình quân đầu người toàn {r.choice(v.PROVINCE)} đạt {r.randint(3, 9)},{r.randint(1, 9)} triệu đồng.", lambda r: f"Mã số BHXH: {v.digits(r, 10)}, mã bệnh nhân {v.digits(r, 2)}-{v.digits(r, 6)}.",
            lambda r: f"Người mắc {r.choice(v.HEALTH)} cần khám lại theo hướng dẫn của Bộ Y tế.", lambda r: f"Chuyên đề: phòng bệnh {r.choice(['tim mạch', 'tiểu đường', 'sốt xuất huyết', 'cúm mùa', 'ung thư vú'])} cho cộng đồng.", lambda r: r.choice(["Máy số 3 bị lỗi cảm biến, chưa được bảo trì.", "Khoa Nội tổng hợp, buồng 204, giường 7.", "Kết quả: đạt.", "Tái khám sau 2 tuần, hạn chế vận động mạnh.", "Phương pháp điều trị: kháng sinh, nghỉ ngơi."]),
            lambda r: f"Nhà máy đặt tại lô {r.choice('ABCD')}{r.randint(1, 30)}, KCN {r.choice(['Tân Tạo', 'Quế Võ', 'Phố Nối', 'Nomura'])}.", lambda r: f"Cấp dưỡng {r.randint(1, 9)}.000.000 đồng/tháng cho con chung.", lambda r: f"Hotline: 1900 {v.digits(r, 4)}.", lambda r: f"Mã đơn hàng: DH{v.digits(r, 8)}, mã nhân viên NV-{v.digits(r, 4)}."]
NAMES = {"Customer": ["Họ và tên", "Họ tên", "Khách hàng", "Người bệnh", "Bệnh nhân", "Tên nhân viên", "Bên vay", "Ông/Bà", "Học sinh", "Người lao động", "Người đề nghị"], "DateOfBirth": ["Ngày sinh", "Sinh ngày", "NS", "Năm sinh", "DOB"],
         "IdentityNumber": ["Số CCCD", "CMND/CCCD", "CCCD số", "Số giấy tờ", "Hộ chiếu"], "Phone": ["Điện thoại", "SĐT", "Di động", "Liên hệ", "Số ĐT"], "Email": ["Email", "Hộp thư", "E-mail"], "BankAccount": ["Số tài khoản", "STK", "TK nhận lương"],
         "TaxCode": ["Mã số thuế", "MST cá nhân"], "Address": ["Địa chỉ", "Thường trú", "Nơi ở hiện tại", "Chỗ ở", "Quê quán"], "Income": ["Lương", "Mức lương", "Thu nhập", "Thực lĩnh", "Lương cơ bản", "Thu nhập hàng tháng", "Lương hưu"],
         "Health": ["Chẩn đoán", "Tình trạng sức khỏe", "Bệnh nền", "Tiền sử bệnh", "Ghi chú sức khỏe", "Kết luận", "Dị ứng", "Bệnh lý"]}
COLS = {"Customer": "ho_ten", "DateOfBirth": "ngay_sinh", "Phone": "dien_thoai", "Email": "email", "Income": "luong", "Health": "benh_ly", "BankAccount": "stk", "Address": "dia_chi", "IdentityNumber": "cccd"}


def val(r, label, p):
    if label == "Customer": return p["shown"]
    if label == "Email": return v.email(r, p["name"])
    if label == "Health": return r.choice(v.HEALTH)
    if label == "TaxCode": return v.digits(r, 10)
    return {"DateOfBirth": v.dob, "IdentityNumber": v.idnum, "Phone": v.phone, "BankAccount": v.bank, "Address": v.address, "Income": v.money}[label](r)


def plain_money(r): return f"{r.randint(40, 600) * 50_000:,}".replace(",", ".")


def form(r):
    out, gold, p = [], [], v.person(r)
    out.append(r.choice(["PHIẾU THÔNG TIN", "HỒ SƠ KHÁCH HÀNG", "TỜ KHAI", "PHIẾU TIẾP NHẬN", "HỒ SƠ NHÂN SỰ", "PHIẾU KHÁM", "GIẤY ĐỀ NGHỊ", "Thông tin:"]))
    labels = ["Customer"] + [lb for lb in NAMES if lb != "Customer" and r.random() < .5]
    if r.random() < .3: r.shuffle(labels)
    sep = r.choice([": ", ": ", " : ", ":\t", " - ", "\t"])
    for lb in labels:
        x = val(r, lb, p)
        if lb == "Health" and r.random() < .35:
            y = r.choice(v.HEALTH); out.append(f"{r.choice(NAMES[lb])}{sep}{x}, {y}"); gold += [[lb, x], [lb, y]]; continue
        if lb == "Income" and r.random() < .3: x = plain_money(r)
        out.append(f"{r.choice(NAMES[lb])}{sep}{x}"); gold.append([lb, x])
        if r.random() < .2: out.append(r.choice(["Giới tính: Nam", "Dân tộc: Kinh", "Quốc tịch: Việt Nam", f"Nghề nghiệp: {r.choice(v.JOBS)}", f"Nơi cấp: Cục CSQLHC về TTXH, ngày cấp {r.randint(1, 28):02}/03/2022"]))
    if r.random() < .5:
        q = v.person(r); out.append(f"{r.choice(['Người liên hệ', 'Người thân', 'Vợ/chồng', 'Quản lý trực tiếp', 'Bác sĩ điều trị', 'Người lập', 'Cán bộ tiếp nhận'])}{sep}{q['shown']}"); gold.append(["Customer", q["shown"]])
    if r.random() < .4:
        nick = f"{p['title'].capitalize() if r.random() < .5 else p['title']} {p['given']}"; out.append(f"{nick} {r.choice(['đã bổ sung hồ sơ', 'được hẹn tái khám', 'đề nghị phản hồi sớm', 'đã hoàn thành thử việc'])}."); gold.append(["Customer", nick])
    return out, gold


def table(r):
    cols = ["Customer"] + r.sample([c for c in COLS if c != "Customer"], r.randint(2, 4))
    sep = r.choice(["\t", "\t", ",", ";", " | "])
    head = [COLS[c] if sep in ",;" else r.choice(NAMES[c]) for c in cols]
    num = r.random() < .5
    out, gold = [sep.join((["STT"] if num else []) + head)], []
    for i in range(r.randint(2, 6)):
        p, row = v.person(r), [str(i + 1)] if num else []
        for c in cols:
            x = plain_money(r) if c == "Income" and r.random() < .6 else val(r, c, p)
            if sep == "," and "," in x: x = x.replace(", ", " - ").replace(",", ".")
            if c == "Health" and r.random() < .45: row.append(r.choice(["không", "", "-", "bình thường"])); continue
            if c == "DateOfBirth" and r.random() < .3: x = f"{r.randint(1955, 2005)}-{r.randint(1, 12):02}-{r.randint(1, 28):02}"
            row.append(x); gold.append([c, x])
        out.append(sep.join(row))
    return out, gold


def story(r):
    p, out, gold = v.person(r), [], []
    ref = r.choice([p["shown"], f"{p['title']} {p['shown']}"]); gold.append(["Customer", p["shown"]])
    nick = f"{p['title']} {p['given']}"
    use = lambda s: gold.append(["Customer", nick]) or s.replace("{n}", nick)
    h, m = r.choice(v.HEALTH), v.money(r)
    bits = [(f"{ref} {r.choice(v.HEALTH_CTX).format(h)}.", [["Health", h]]), (f"{ref} làm {r.choice(v.JOBS)} tại {r.choice(v.COMPANY)}, {r.choice(['lương', 'thu nhập', 'thu nhập bình quân', 'kiếm được khoảng'])} {m}.", [["Income", m]])]
    t, g = r.choice(bits); out.append(t); gold += g
    if r.random() < .6:
        h2 = r.choice(v.HEALTH); out.append(use(r.choice(["Gần đây {n} lại " + r.choice(["bị ", "phát hiện "]) + h2 + ".", "Theo hồ sơ, {n} từng " + h2 + " nên cần theo dõi."]))); gold.append(["Health", h2])
    if r.random() < .5:
        x = v.phone(r); out.append(f"{r.choice(['Gọi', 'Liên hệ', 'alo', 'Nhắn'])} {x} {r.choice(['để xác nhận', 'nhé', 'gặp trực tiếp'])}."); gold.append(["Phone", x])
    if r.random() < .4:
        a = v.address(r); out.append(f"Hiện {r.choice(['ở', 'cư trú tại', 'sống tại'])} {a}."); gold.append(["Address", a])
    if r.random() < .3: out = [f"[{r.randint(7, 21):02}:{r.randint(0, 59):02}] {s}" for s in out]
    return [" ".join(out)] if r.random() < .6 else out, gold


def negative(r):
    n = r.randint(2, 7)
    return [r.choice(DISTRACT)(r) if r.random() < .75 else r.choice(FILL) for _ in range(n)], []


def make(r: random.Random) -> dict:
    out, gold = [], []
    for _ in range(r.choice([1, 1, 1, 2, 2, 3])):
        lines, g = r.choices([form, table, story, negative], [4, 3, 4, 2])[0](r)
        for s in (r.sample(FILL, r.choice([0, 0, 1, 2])) + [d(r) for d in r.sample(DISTRACT, r.choice([0, 0, 1, 2]))]): lines.insert(r.randint(0, len(lines)) if "\t" not in "".join(lines) else len(lines), s)
        out += lines + ([""] if r.random() < .5 else [])
        gold += g
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    return {"text": text, "gold": gold}


if __name__ == "__main__":
    r = random.Random(1)
    for _ in range(4):
        d = make(r); print(d["text"], "\n", d["gold"], "\n----")
