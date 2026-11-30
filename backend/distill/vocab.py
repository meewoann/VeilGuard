"""Fake values for the synthetic training documents (backend/distill/gen.py). Nothing here comes from real people, and none of
the fixtures' / eval set's values are used (checked by gen.py)."""
import random

SUR = ("Nguyễn Nguyễn Nguyễn Trần Trần Lê Lê Phạm Hoàng Huỳnh Phan Vũ Võ Đặng Bùi Đỗ Hồ Ngô Dương Lý Đào Đoàn Vương Trịnh Trương Lâm Mai Tô "
       "Hà Tạ Chu Cao Lương Đinh Quách Thái La Lưu Kiều Tăng Châu Phùng Doãn Triệu Nghiêm Hứa Khúc Mạc Lã Thân Tôn Diệp Giang Kim Khổng "
       "Ma Nông Vi Lò Quàng Cầm Sùng Giàng Thào Vàng Hà Y Rơ Ksor Đàm Bế Hoàng Phương Ninh Tống Cù Đồng Viên Ông Bạch Văn Nhữ Lục Ân").split()
MID_M = "Văn Văn Đức Minh Quốc Hữu Công Thành Xuân Ngọc Trọng Đình Gia Bảo Tuấn Anh Quang Duy Hoàng Thế Viết Mạnh Nhật Khắc Bá Phúc A".split()
MID_F = "Thị Thị Thị Ngọc Thu Minh Thanh Kim Bích Hồng Phương Thùy Diệu Mỹ Quỳnh Khánh Hoài Bảo Mai Cẩm Tuyết Như Thị Ngọc Thị Thu Thị Minh".split()
GIV_M = ("Anh Bình Cường Dũng Đạt Đông Giang Hải Hiếu Hòa Hoàng Hùng Huy Khang Khánh Khoa Kiên Lâm Long Lộc Mạnh Minh Nam Nghĩa Nhân Phong Phú "
         "Phúc Phước Quân Quang Quyết Sang Sơn Tài Tân Thái Thắng Thành Thiện Thịnh Tiến Toàn Trí Trung Tú Tuấn Tùng Vinh Vũ Vượng Chiến Đệ Páo Dơ Sinh Chính").split()
GIV_F = ("An Ánh Bích Châu Chi Diễm Diệp Dung Duyên Đào Giang Hà Hạnh Hằng Hiền Hoa Hồng Huệ Hương Huyền Khuê Lan Lê Liên Linh Loan Ly Mai My Nga Ngân "
         "Ngọc Nguyệt Nhi Nhung Oanh Phương Quyên Quỳnh Tâm Thảo Thơ Thu Thúy Thủy Thư Trang Trâm Trinh Tuyền Uyên Vân Vy Xuân Yến Mỷ Xiêm Nương").split()
TITLE_M = ["anh", "ông", "chú", "em", "bác", "cậu"]
TITLE_F = ["chị", "bà", "cô", "em", "bác", "dì"]

HEALTH = """tăng mỡ máu; gan nhiễm mỡ độ 2; viêm gan C mạn tính; xơ gan; ung thư vú giai đoạn 2; ung thư dạ dày; ung thư phổi; ung thư tuyến giáp; u xơ tử cung; u nang buồng trứng;
đa nang buồng trứng; lạc nội mạc tử cung; vô sinh thứ phát; hiếm muộn; mang thai 14 tuần; mang thai đôi; thai 28 tuần; sảy thai; tiền sản giật; đái tháo đường thai kỳ; tiểu đường tuýp 2;
tiểu đường type 1; huyết áp thấp; cao huyết áp; rối loạn tiền đình; thiếu máu cơ tim; nhồi máu cơ tim; suy tim độ 3; rối loạn nhịp tim; rung nhĩ; hở van hai lá; bệnh tim bẩm sinh; đột quỵ nhẹ;
tai biến mạch máu não; xuất huyết não; liệt nửa người; liệt dây thần kinh số 7; động kinh; Parkinson; Alzheimer; sa sút trí tuệ; đau nửa đầu Migraine; mất ngủ kinh niên; trầm cảm; trầm cảm sau sinh;
rối loạn lo âu; rối loạn lưỡng cực; tâm thần phân liệt; tự kỷ; tăng động giảm chú ý; nghiện rượu; cai nghiện ma túy; HIV dương tính; nhiễm HIV; giang mai; lậu; viêm gan siêu vi B; lao phổi; lao hạch;
hen phế quản; viêm phế quản mạn; viêm phổi; COPD; tràn dịch màng phổi; hậu COVID-19; sốt xuất huyết; sốt rét; thủy đậu; sởi; quai bị; tay chân miệng; viêm xoang; viêm amidan mạn; viêm tai giữa;
điếc tai trái; thính lực kém; cận thị 6 độ; đục thủy tinh thể; tăng nhãn áp; bong võng mạc; mù màu; viêm loét dạ dày; trào ngược dạ dày thực quản; viêm đại tràng; trĩ độ 3; sỏi mật; sỏi niệu quản; viêm ruột thừa;
suy thận mạn giai đoạn 3; viêm cầu thận; chạy thận nhân tạo; viêm đường tiết niệu; phì đại tuyến tiền liệt; gút; gout mạn; viêm khớp dạng thấp; thoái hóa cột sống; thoát vị đĩa đệm L4-L5; loãng xương;
gãy xương đùi phải; gãy tay trái; chấn thương sọ não; đứt dây chằng chéo trước; trật khớp vai; cong vẹo cột sống; lupus ban đỏ; vẩy nến; viêm da cơ địa; chàm; bạch biến; mề đay mạn tính; cường giáp; suy giáp;
bướu cổ; basedow; thiếu máu; thalassemia; máu khó đông; bạch cầu cấp; suy giảm miễn dịch; dị ứng hải sản; dị ứng thuốc kháng sinh; dị ứng phấn hoa; béo phì độ 1; suy dinh dưỡng; hội chứng Down; bại não;
khuyết tật vận động; cụt chân phải; nhiễm độc chì; bụi phổi silic; điếc nghề nghiệp; stress nặng; rối loạn giấc ngủ; hội chứng ống cổ tay; ngộ độc thực phẩm; bỏng độ 2; polyp đại tràng; nang thận; u lành tuyến vú;
HbA1c 8,2%; men gan cao; mỡ máu 6,5 mmol/L; huyết áp 160/95; đường huyết 11 mmol/L; nhóm máu O; âm tính với HIV; dương tính với viêm gan B; giảm tiểu cầu; viêm màng não; nhiễm khuẩn huyết; zona thần kinh;
ghép thận năm 2019; đặt stent mạch vành; mổ cắt túi mật; phẫu thuật thay khớp háng; xạ trị vùng cổ; hóa trị đợt 3; khuyết tật nặng; suy nhược cơ thể; đau thần kinh tọa; viêm tụy cấp; xơ vữa động mạch""".replace("\n", " ")
HEALTH = [h.strip() for h in HEALTH.split(";") if h.strip()]
HEALTH_CTX = ["đang điều trị {}", "có tiền sử {}", "bị {}", "được chẩn đoán {}", "mắc {}", "chẩn đoán: {}", "bệnh nền {}", "tiền sử bệnh: {}", "tình trạng sức khỏe: {}", "ghi chú sức khỏe: {}", "phát hiện {}", "kết luận: {}"]

PROVINCE = """Hà Nội;TP Hồ Chí Minh;Đà Nẵng;Hải Phòng;Cần Thơ;tỉnh Nghệ An;tỉnh Thanh Hóa;tỉnh Bắc Ninh;tỉnh Thái Nguyên;tỉnh Lào Cai;tỉnh Sơn La;tỉnh Hòa Bình;tỉnh Quảng Ninh;tỉnh Nam Định;tỉnh Thái Bình;
tỉnh Quảng Nam;tỉnh Bình Định;tỉnh Khánh Hòa;tỉnh Gia Lai;tỉnh Đắk Lắk;tỉnh Lâm Đồng;tỉnh Đồng Nai;tỉnh Long An;tỉnh Tiền Giang;tỉnh An Giang;tỉnh Kiên Giang;tỉnh Cà Mau;tỉnh Bến Tre;TP Vinh;TP Đà Lạt;TP Biên Hòa;TP Nha Trang;TP Quy Nhơn""".replace("\n", "").split(";")
STREET = """Nguyễn Trãi;Láng Hạ;Cầu Giấy;Trường Chinh;Lê Văn Sỹ;Cách Mạng Tháng Tám;Võ Văn Tần;Điện Biên Phủ;Hai Bà Trưng;Bạch Đằng;Phạm Ngũ Lão;Nguyễn Văn Cừ;Hoàng Hoa Thám;Lạc Long Quân;Âu Cơ;Tôn Đức Thắng;Hùng Vương;Quang Trung;Ngô Quyền;
Phan Chu Trinh;Trần Phú;Lý Tự Trọng;Đội Cấn;Thụy Khuê;Khâm Thiên;Bà Triệu;Minh Khai;Tân Mai;Xã Đàn;Giải Phóng;30 Tháng 4;3 Tháng 2""".replace("\n", "").split(";")
WARD = "Tân Bình;Hòa Khánh;Phú Nhuận;Đông Hưng;Mỹ An;Thạnh Lộc;An Phú;Vĩnh Niệm;Cát Linh;Dịch Vọng;Yên Hòa;Hưng Dũng;Quang Trung;Trung Tự;Long Biên;Bình Thọ;Hiệp Thành;Tân Phong;Vạn Phúc;Nghĩa Tân;Xuân La;Phước Long;Thanh Bình;Bắc Cường".split(";")
DIST = "quận Đống Đa;quận Thanh Xuân;quận 3;quận 7;quận Bình Thạnh;quận Hải Châu;quận Ngô Quyền;huyện Đông Anh;huyện Hóc Môn;huyện Diễn Châu;huyện Mai Sơn;huyện Tân Yên;thị xã Từ Sơn;huyện Châu Thành;quận Gò Vấp;huyện Krông Pắc;quận Ninh Kiều;huyện Văn Bàn;TP Thủ Đức".split(";")
HAMLET = "thôn Đông;thôn Hạ;ấp 3;ấp Bình Hòa;bản Nà Ngòi;bản Mường;xóm 7;xóm Chùa;thôn Trung Tâm;tổ dân phố 12;khu phố 4;buôn Ea Kmat;thôn Vân Trì;xóm Đình".split(";")
COMPANY = """Công ty TNHH Thương mại Đại Phát;Công ty CP Công nghệ Sao Bắc;Công ty CP Xây dựng Hồng Hà;Công ty TNHH May Việt Thắng Lợi;Công ty CP Dược phẩm An Khang;Công ty CP Vận tải Biển Đông Á;Tập đoàn Hoàng Long;
Công ty TNHH Nông sản Xanh;Công ty CP Phần mềm Trí Việt;Ngân hàng TMCP Á Châu;Ngân hàng Agribank chi nhánh Cầu Giấy;BIDV chi nhánh Sở Giao dịch 1;Vietinbank;MB Bank;VPBank;Công ty Bảo hiểm Bảo Việt;Công ty Tài chính Tín Phát""".replace("\n", "").split(";")
HOSP = "Bệnh viện Chợ Rẫy;Bệnh viện Việt Đức;Bệnh viện K;Bệnh viện Từ Dũ;Bệnh viện Đa khoa tỉnh Nghệ An;Phòng khám Hoàn Mỹ;Bệnh viện 108;Trung tâm Y tế huyện Mai Sơn;Bệnh viện Phụ sản Trung ương;Viện Tim mạch;Bệnh viện Nhi Đồng 1".split(";")
DOM = "gmail.com;gmail.com;yahoo.com;outlook.com;hotmail.com;icloud.com;fpt.vn;dai-phat.vn;saobac.com.vn;edu.vn;viettel.vn".split(";")

JOBS = "kế toán;kỹ sư;nhân viên kinh doanh;giáo viên;công nhân;lái xe;điều dưỡng;trưởng phòng;bảo vệ;lập trình viên;thủ kho;nhân viên bán hàng;nông dân;thợ may;đầu bếp;quản đốc".split(";")


def noaccent(s: str) -> str:
    import unicodedata
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()


def person(r: random.Random) -> dict:
    male = r.random() < .5
    k = r.random()
    mid = r.choice(MID_M if male else MID_F)
    giv = r.choice(GIV_M if male else GIV_F)
    sur = r.choice(SUR)
    name = f"{sur} {giv}" if k < .08 else f"{sur} {mid} {giv}" if k < .7 else f"{sur} {mid} {r.choice(MID_M if male else MID_F)} {giv}"
    shown = name.upper() if r.random() < .25 else name
    return {"name": name, "shown": shown, "given": giv, "male": male, "title": r.choice(TITLE_M if male else TITLE_F)}


def digits(r, n): return "".join(r.choice("0123456789") for _ in range(n))


def phone(r):
    d = "0" + r.choice("35789") + digits(r, 8)
    return r.choice([d, d, f"{d[:4]} {d[4:7]} {d[7:]}", f"{d[:4]}.{d[4:7]}.{d[7:]}", f"{d[:3]} {d[3:6]} {d[6:]}", f"+84 {d[1:4]} {d[4:7]} {d[7:]}", f"{d[:4]}-{d[4:7]}-{d[7:]}"])


def cccd(r): return r.choice(["001", "024", "038", "040", "049", "056", "068", "075", "082", "091", "096"]) + r.choice("0123") + digits(r, 8)
def idnum(r): return r.choice([cccd(r)] * 5 + [digits(r, 9), r.choice("BCP") + digits(r, 7)])


def bank(r):
    d = digits(r, r.choice([9, 10, 12, 13, 14]))
    return r.choice([d, d, " ".join(d[i:i + 4] for i in range(0, len(d), 4))])


def dob(r):
    d, m, y = r.randint(1, 28), r.randint(1, 12), r.randint(1948, 2012)
    return r.choice([f"{d:02}/{m:02}/{y}"] * 5 + [f"{d}/{m}/{y}", f"{d:02}-{m:02}-{y}", f"{d:02}.{m:02}.{y}", f"ngày {d} tháng {m} năm {y}", f"{d} tháng {m} năm {y}", str(y)])


def address(r):
    num = r.choice([str(r.randint(1, 480)), f"{r.randint(1, 99)}/{r.randint(1, 40)}", f"{r.randint(1, 200)}{r.choice('ABC')}"])
    k = r.random()
    if k < .45:
        s = r.choice([f"Số {num} đường {r.choice(STREET)}", f"{num} {r.choice(STREET)}", f"số {num} ngõ {r.randint(2, 300)} {r.choice(STREET)}", f"{num} hẻm {r.randint(2, 99)} {r.choice(STREET)}",
                      f"căn hộ {r.randint(2, 30):02}{r.randint(1, 20):02} chung cư {r.choice(['Sunrise', 'Bình Minh', 'Linh Đàm', 'Golden Palm', 'Him Lam'])}, {r.choice(STREET)}"])
        parts = [s, f"phường {r.choice(WARD)}", r.choice(DIST), r.choice(PROVINCE)]
        if r.random() < .3: parts.pop(1)
    else:
        parts = [r.choice(HAMLET), f"xã {r.choice(WARD)}", r.choice(DIST), r.choice(PROVINCE)]
        if r.random() < .2: parts.pop(2)
        if r.random() < .2: parts[0] = f"số nhà {r.randint(1, 90)}, {parts[0]}"
    if r.random() < .25: parts.pop()
    return ", ".join(parts)


def money(r, lo=4, hi=95):
    v = r.randint(lo * 2, hi * 2) / 2
    full = f"{int(v * 1_000_000):,}".replace(",", ".")
    tr = f"{v:g}".replace(".", ",")
    per = r.choice(["/tháng", "/tháng", "/tháng", " mỗi tháng", " một tháng", ""])
    return r.choice([f"{full} đồng{per}", f"{full} đồng{per}", f"{full} VNĐ{per}", f"{full}đ{per}", f"{tr} triệu đồng{per}", f"{tr} triệu{per or '/tháng'}", f"{full} VND{per}",
                     f"{r.randint(4, 40) * 100:,} USD".replace(",", ".") + per, f"{r.randint(8, 90) * 10} triệu đồng/năm", f"{tr}tr{per or '/tháng'}", f"{r.randint(1, 4)},{r.randint(1, 9)} tỷ đồng/năm"])


def email(r, name):
    w = noaccent(name).split()
    return r.choice([f"{w[-1]}.{''.join(x[0] for x in w[:-1])}", "".join(w), f"{w[-1]}{r.randint(70, 999)}", f"{w[-1]}_{w[0]}{r.randint(1, 99)}", f"{w[0]}{w[-1]}.{r.randint(1970, 2005)}"]) + "@" + r.choice(DOM)

# More wordings, as people actually write them (none of them is in the eval set)
HEALTH += [h.strip() for h in """sốt cao liên tục 3 ngày; ho ra máu; đau ngực trái; khó thở khi gắng sức; chóng mặt, buồn nôn; mất trí nhớ ngắn hạn; nói ngọng; chậm phát triển ngôn ngữ; hay co giật; liệt hai chân; mất một mắt; cụt hai ngón tay;
đi lại phải chống nạng; nằm liệt giường; phải thở máy; phải chạy thận; phải tiêm insulin hằng ngày; đang uống thuốc chống đông; đang hóa trị; vừa mổ ruột thừa; mới sinh mổ; có bầu 5 tháng; hiếm muộn 6 năm; đã triệt sản; từng phá thai; mãn kinh sớm;
nghiện ma túy đá; nghiện thuốc lá nặng; nghiện game; hay lên cơn hoảng loạn; sang chấn tâm lý; stress sau chấn thương; tự ti, ngại giao tiếp; từng nhập viện tâm thần; bị xâm hại; suy dinh dưỡng thể thấp còi; thừa cân; tật khúc xạ; loạn thị; lé mắt; nhược thị;
sâu răng hàm số 6; viêm nha chu; thủng màng nhĩ; viêm thanh quản; polyp mũi; ngưng thở khi ngủ; giãn phế quản; xẹp phổi; phổi có nốt mờ; tràn khí màng phổi; viêm cơ tim; hẹp van động mạch chủ; bệnh cơ tim giãn; block nhánh phải; suy van tĩnh mạch; phình động mạch chủ;
thuyên tắc phổi; viêm tắc động mạch; phù nề hai chân; nhiễm giun đũa; nhiễm HP; viêm gan tự miễn; gan to; lách to; xuất huyết tiêu hóa; hẹp môn vị; tắc ruột; lồng ruột; táo bón mạn; hội chứng ruột kích thích; rò hậu môn; thoát vị bẹn; thận đa nang; sỏi bàng quang; tiểu đêm; tiểu buốt; tiểu ra máu;
rối loạn cương dương; tinh trùng yếu; viêm âm đạo; u xơ tuyến vú; ung thư cổ tử cung; ung thư gan giai đoạn cuối; ung thư máu; u não; u đại tràng; khối u ác tính; di căn xương; tế bào bất thường; viêm khớp gối; tràn dịch khớp gối; đau vai gáy; gai cột sống; trượt đốt sống; hoại tử chỏm xương đùi;
gãy xương quai xanh; rạn xương sườn; bong gân cổ chân; đứt gân gót; vỡ lá lách; vết thương hở vùng trán; bỏng nước sôi vùng ngực; chó cắn ở bắp chân; tai nạn mất sức lao động 35%; thương binh hạng 2/4; nhiễm chất độc da cam; khuyết tật trí tuệ; câm điếc; mù một mắt; teo cơ; loạn dưỡng cơ; đa xơ cứng; xơ cứng bì;
viêm cột sống dính khớp; sốt thấp khớp; tan máu bẩm sinh; thiếu G6PD; rối loạn đông máu; hạ canxi máu; tăng axit uric; mỡ máu cao; đường huyết lúc đói 7,8; tiền đái tháo đường; kháng insulin; suy thượng thận; lùn tuyến yên; dậy thì sớm; chlamydia; sùi mào gà; herpes; viêm gan A; COVID-19; cúm A; bạch hầu; ho gà; dại; viêm não Nhật Bản; tan huyết sơ sinh;
vàng da sơ sinh; sinh non 32 tuần; hở hàm ếch; tim bẩm sinh; dị tật bàn chân khoèo; nổi mẩn ngứa; nấm da; ghẻ; mụn trứng cá nặng; rụng tóc từng mảng; sẹo lồi; loét tì đè; nhiễm trùng vết mổ; sốc phản vệ; dị ứng đậu phộng; dị ứng sữa bò; dị ứng aspirin; không dung nạp lactose; say xe nặng; sợ độ cao; mắc bệnh hiểm nghèo; sức khỏe loại 4; không đủ sức khỏe làm việc trên cao""".replace("\n", " ").split(";") if h.strip()]

_money = money


def money(r, lo=4, hi=95):  # noqa: F811  (the plain formats above, plus spoken ones)
    if r.random() < .75: return _money(r, lo, hi)
    n, k = r.randint(3, 60), r.choice(["", " rưỡi"])
    return r.choice([f"{n} triệu{k} một tháng", f"{n} triệu{k}/tháng", f"khoảng {n} triệu", f"{n}-{n + r.randint(1, 5)} triệu/tháng", f"{r.randint(120, 900)} nghìn một ngày", f"{r.randint(100, 800)}.000 đồng/ngày công", f"{n}tr{r.randint(1, 9)}", f"{n} củ/tháng",
                     f"{r.randint(1, 9)} trăm nghìn mỗi ngày", f"{n * 10} triệu mỗi năm", f"{r.choice([600, 850, 1200, 1500, 2200, 3000])} USD/tháng", f"${r.randint(5, 60) * 100}", f"gross {n} triệu", f"{n} triệu net", f"hơn {n} triệu đồng"])
