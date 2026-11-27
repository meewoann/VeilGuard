from app.rules import detect


def test_reference_sample():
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
    assert all(e.source == "rule" and sample[e.start:e.end] == e.text for e in ents)
    got ={e.text: e.label for e in ents}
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


def test_names_off_skips_surname_fallback():
    assert not [e for e in detect("Họ và tên: Nguyễn Văn Anh, SĐT 0912345678", names=False) if e.label == "Customer"]
