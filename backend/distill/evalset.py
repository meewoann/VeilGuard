"""Hand-written evaluation documents for the LLM layer: never used for training or for choosing prompts. {{Label|value}} marks
gold. Fake people. Written independently of vocab.py: about half of the conditions, names and formats do not occur there."""
import re

DOCS = {
"email_nhansu": """Kính gửi phòng Nhân sự,
Em là {{Customer|Tiêu Bảo Trân}}, nhân viên phòng Thiết kế, mã nhân viên NV-0231.
Em viết mail này xin nghỉ không lương 2 tháng từ ngày 15/01/2027. Đầu tháng em đi khám, bác sĩ kết luận em bị {{Health|rối loạn ăn uống}} kèm {{Health|suy nhược thần kinh}} nên cần nghỉ ngơi hoàn toàn.
Mức lương hiện tại của em là {{Income|21.300.000 đ/tháng}}, em đồng ý không hưởng lương trong thời gian này.
Công việc em đã bàn giao cho {{Customer|chị Phượng}} bên nhóm Marketing.
Có gì gấp mọi người gọi em qua số {{Phone|0865 201 774}} nhé.
Em cảm ơn ạ.""",
"zalo": """[09:12] Hậu: ê biết tin gì chưa
[09:12] Nga: tin gì
[09:13] Hậu: {{Customer|anh Toản}} phòng kỹ thuật phải mổ {{Health|u tuyến yên}} đó, nằm viện từ hôm thứ 2
[09:14] Nga: trời, hèn gì tháng rồi thấy ảnh xin ứng lương
[09:15] Hậu: ừ lương ảnh có {{Income|14 củ rưỡi một tháng}} mà nuôi 3 đứa con
[09:16] Nga: góp tiền thì chuyển vô đâu
[09:17] Hậu: stk vợ ảnh {{BankAccount|060214578899}} sacombank, tên {{Customer|LÂM THỊ BÉ BA}}""",
"giay_ra_vien": """SỞ Y TẾ TỈNH QUẢNG TRỊ
BỆNH VIỆN ĐA KHOA KHU VỰC TRIỆU HẢI
GIẤY RA VIỆN
Họ tên người bệnh: {{Customer|HỒ VĂN LỆ}}    Tuổi: 63    Giới: Nam
Dân tộc: Pa Cô    Nghề nghiệp: làm rẫy
Mã số BHXH/Thẻ BHYT số: 4512893305
Địa chỉ: {{Address|thôn Kỳ Nơi, xã Lìa, huyện Hướng Hóa, tỉnh Quảng Trị}}
Vào viện lúc: 08 giờ 15 phút, ngày 02/11/2026
Ra viện lúc: 10 giờ 00 phút, ngày 09/11/2026
Chẩn đoán: {{Health|viêm phổi thùy dưới phải}}; {{Health|bệnh phổi tắc nghẽn mạn tính}}
Phương pháp điều trị: kháng sinh, giãn phế quản, thở oxy
Ghi chú: tái khám sau 7 ngày, kiêng thuốc lá.
Trưởng khoa: BSCKII. {{Customer|Văn Thị Mộng Tuyền}}""",
"hop_dong_thue_nha": """HỢP ĐỒNG THUÊ CĂN HỘ
Bên A (bên cho thuê): Bà {{Customer|Đoàn Lê Bảo Ngân}}, CCCD {{IdentityNumber|079186012233}}, trú tại {{Address|lô B2 cư xá Thanh Đa, phường 27, quận Bình Thạnh}}.
Bên B (bên thuê): Ông {{Customer|Trương Hoàng Phi Long}}, hộ chiếu {{IdentityNumber|C4821907}}, điện thoại {{Phone|+84 936 118 205}}.
Điều 1. Bên A cho bên B thuê căn hộ 1204, giá thuê 12.500.000 đồng/tháng, đặt cọc 25.000.000 đồng.
Điều 2. Tiền thuê chuyển vào tài khoản {{BankAccount|1017 8822 3341}} của bên A tại VietinBank trước ngày 05 hằng tháng.
Điều 3. Mọi tranh chấp giải quyết tại Tòa án nhân dân quận Bình Thạnh.""",
"ho_so_vay": """TỜ TRÌNH THẨM ĐỊNH KHÁCH HÀNG CÁ NHÂN
Khách hàng: {{Customer|Mạc Thế Nhân}} - sinh năm {{DateOfBirth|1984}}
Nguồn trả nợ: lương kỹ sư trưởng {{Income|48,5 triệu đồng/tháng}} tại Công ty CP Cơ điện Nam Triều; vợ là {{Customer|Ngô Diệu Ái}} bán hàng online, thu nhập bình quân {{Income|hơn 20 triệu mỗi tháng}}.
Tài sản bảo đảm: thửa đất số 88, tờ bản đồ 14, định giá 2,9 tỷ đồng.
Khoản vay đề nghị: 1.450.000.000 đồng, thời hạn 180 tháng, lãi suất 8,2%/năm.
Lưu ý: khách hàng từng đặt {{Health|máy tạo nhịp tim}} năm 2022, đề nghị mua kèm bảo hiểm khoản vay.
Doanh thu công ty nơi khách hàng làm việc năm 2025 đạt 312 tỷ đồng.""",
"phieu_luong": """PHIẾU LƯƠNG THÁNG 10/2026
Mã NV: 10452
Họ và tên: {{Customer|Bùi Phạm Gia Hân}}
Bộ phận: Chuyền may 4
Lương cơ bản: {{Income|7.250.000}}
Phụ cấp chuyên cần: 500.000
Tăng ca 32 giờ: 1.920.000
Khấu trừ BHXH: 761.250
Thực lĩnh: {{Income|8.908.750 đồng}}
Chuyển khoản: {{BankAccount|19036677881014}} Techcombank""",
"csvc_crm": """GHI CHÚ CUỘC GỌI CSKH #88213
KH: {{Customer|Cao Tường Vi}} | SĐT: {{Phone|0794.556.013}} | Email: {{Email|tuongvi.cao@proton.me}}
Nội dung: KH hỏi quyền lợi bảo hiểm cho con trai {{DateOfBirth|14/06/2021}}, bé bị {{Health|tim bẩm sinh thông liên thất}}. Đã giải thích điều khoản loại trừ bệnh bẩm sinh.
KH nói chồng là {{Customer|anh Thuận}} mới mất việc, xin giãn phí quý IV.
Kết quả: chuyển phòng Nghiệp vụ, hẹn gọi lại 16h ngày 12/11.""",
"bien_ban_tai_nan": """BIÊN BẢN ĐIỀU TRA TAI NẠN LAO ĐỘNG
Vào hồi 14h20 ngày 18/09/2026 tại xưởng dập số 2, Công ty TNHH Kim khí Tân Hòa Phát (đường số 6, KCN Sóng Thần).
Người bị nạn: {{Customer|Thạch Sô Phi}}, sinh ngày {{DateOfBirth|20/02/1999}}, bậc thợ 3/7.
Thương tích: {{Health|dập nát ngón trỏ và ngón giữa bàn tay trái}}, {{Health|tỷ lệ thương tật 18%}}.
Người làm chứng: {{Customer|Nguyễn Hồ Hải Đăng}} và {{Customer|Danh Thị Sà Rây}}.
Theo lời {{Customer|anh Đăng}}, máy dập số 4 đã báo lỗi từ sáng nhưng chưa được kiểm tra.
Nguyên nhân: không có cơ cấu che chắn. Thiệt hại ước tính 40 triệu đồng.""",
"don_hoc_phi": """CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
Độc lập - Tự do - Hạnh phúc
ĐƠN XIN MIỄN GIẢM HỌC PHÍ
Kính gửi: Ban Giám hiệu Trường Đại học Sư phạm Đà Nẵng
Em tên là: {{Customer|A Lăng Thị Bơn}}, sinh viên lớp 24CTM1
Quê quán: {{Address|thôn A Grồng, xã A Tiêng, huyện Tây Giang}}
Gia đình em thuộc hộ nghèo. Cha em là {{Customer|A Lăng Nhút}} bị {{Health|mù hai mắt}} do tai nạn mìn, mẹ em {{Health|suy thận phải lọc máu}} mỗi tuần ba lần. Cả nhà chỉ trông vào tiền công của anh trai khoảng {{Income|3 triệu rưỡi một tháng}}.
Em kính mong nhà trường xem xét.""",
"tu_van_tam_ly": """PHIẾU THAM VẤN SỐ 07
Thân chủ: T.N.Q (tên thật {{Customer|Trần Nhã Quyên}}), {{DateOfBirth|30.4.2006}}, học sinh lớp 12 chuyên Anh.
Thân chủ được mẹ, cô {{Customer|Lệ Thu}}, đưa tới vì {{Health|tự làm đau bản thân}} và {{Health|có ý nghĩ tự tử}} trong ba tuần gần đây. Trước đó em từng dùng thuốc chống trầm cảm tại Viện Sức khỏe Tâm thần.
Đánh giá sơ bộ: {{Health|rối loạn nhân cách ranh giới}}, cần chuyển chuyên khoa.
Người tham vấn: ThS. {{Customer|Uông Minh Triết}}""",
"hop_dong_lao_dong": """HỢP ĐỒNG LAO ĐỘNG SỐ 118/2026/HĐLĐ
Người sử dụng lao động: Công ty Cổ phần Thực phẩm Sạch Vĩnh An, mã số doanh nghiệp 0312998877.
Đại diện: ông {{Customer|Quản Trọng Khôi}}, chức vụ Giám đốc.
Người lao động: {{Customer|PHÙ LÊ KIM CHI}}, sinh ngày {{DateOfBirth|07/07/1995}}, CCCD số {{IdentityNumber|094195006611}}, MST cá nhân: {{TaxCode|8455012377}}.
Chỗ ở: {{Address|212/5B Nguyễn Văn Linh, khóm 3, phường 2, TP Sóc Trăng}}
Điều 3. Mức lương chính: {{Income|11.800.000 VND/tháng}}. Phụ cấp ăn ca 730.000 đồng.
Điều 4. Làm việc 8 giờ/ngày, nghỉ Chủ nhật.""",
"bao_cao_ctxh": """BÁO CÁO TRƯỜNG HỢP (lưu hành nội bộ)
Em {{Customer|Lừu Thị Pà}}, 9 tuổi, sống cùng bà nội {{Customer|Giàng Thị Dợ}} ở {{Address|bản Háng Đề Chu, xã Lao Chải, huyện Mù Cang Chải}}. Bố em đi trại vì ma túy, mẹ bỏ đi Trung Quốc.
Em {{Health|bị khiếm thính bẩm sinh}}, chưa có giấy xác nhận khuyết tật. Bà {{Customer|Dợ}} già yếu, {{Health|run tay chân, đi lại khó}}, trợ cấp tuổi già {{Income|500.000 đồng/tháng}}.
Đề xuất: hỗ trợ khẩn cấp gạo và đưa em vào trường chuyên biệt của tỉnh Yên Bái.""",
"bang_luong_tab": """STT\tHọ tên\tChức vụ\tLương tháng\tSố tài khoản\tGhi chú
1\t{{Customer|Vũ Đăng Khoa Nguyên}}\tTrưởng ca\t{{Income|16.400.000}}\t{{BankAccount|0071000998123}}\t
2\t{{Customer|Nhâm Thị Út}}\tCông nhân\t{{Income|9.150.000}}\t{{BankAccount|0071000998456}}\tnghỉ {{Health|thai sản}}
3\t{{Customer|Kpă H'Nhi}}\tCông nhân\t{{Income|8.720.000}}\t{{BankAccount|0071000998789}}\tđang điều trị {{Health|viêm da tiếp xúc}}""",
"khach_hang_csv": """ma_kh,ho_ten,ngay_sinh,dien_thoai,email,benh_ly
KH01,{{Customer|Đinh Công Tráng Sĩ}},{{DateOfBirth|1979-05-21}},{{Phone|0912667001}},{{Email|trangsi79@mail.vn}},{{Health|giãn tĩnh mạch chân}}
KH02,{{Customer|Từ Ái Mỹ}},{{DateOfBirth|1988-11-02}},{{Phone|0368900145}},{{Email|aimy.tu@mail.vn}},không
KH03,{{Customer|Lương Bằng Quân}},{{DateOfBirth|1965-01-30}},{{Phone|0989332210}},{{Email|quanlb@mail.vn}},{{Health|bệnh Crohn}}""",
"ly_hon": """ĐƠN YÊU CẦU CÔNG NHẬN THUẬN TÌNH LY HÔN
Họ tên chồng: {{Customer|Thân Đức Cảnh}}, sinh ngày {{DateOfBirth|11/9/1980}}
Họ tên vợ: {{Customer|Mẫn Thị Kiều Oanh}}, sinh ngày {{DateOfBirth|25/12/1985}}
Nơi cư trú: {{Address|số 7 ngách 110/25 Trần Duy Hưng, phường Trung Hòa}}
Chúng tôi kết hôn năm 2008, có hai con chung. Từ 2023 vợ chồng ly thân do {{Customer|anh Cảnh}} {{Health|nghiện cờ bạc và rượu}}.
Về cấp dưỡng: {{Customer|anh Cảnh}} cấp dưỡng 4.000.000 đồng/tháng cho mỗi con. Thu nhập của {{Customer|chị Oanh}} là {{Income|17.000.000 đồng/tháng}}.""",
"quyen_gop": """CẦN LẮM NHỮNG TẤM LÒNG
Chú {{Customer|Sáu Lến}} (tên thật {{Customer|Phan Văn Lến}}, {{Address|ấp Rạch Dơi, xã Tân Ân, huyện Ngọc Hiển}}) làm nghề vá lưới. Tháng trước chú bị {{Health|uốn ván}} sau khi đạp đinh, nay đang thở máy tại Bệnh viện Cà Mau. Vợ chú, dì {{Customer|Bảy Nhàn}}, {{Health|bướu giáp nhân}} nhiều năm không có tiền mổ.
Mỗi ngày hai vợ chồng kiếm chừng {{Income|150 ngàn}}.
Giúp đỡ xin gọi {{Phone|0845 99 00 12}} gặp {{Customer|Phan Thị Cẩm Nhung}} (con gái).""",
"quyet_dinh": """QUYẾT ĐỊNH
Về việc nâng bậc lương
Điều 1. Nâng lương cho bà {{Customer|Ứng Hoài Thương}}, chuyên viên phòng Tổng hợp, từ {{Income|13.600.000 đồng}} lên {{Income|15.900.000 đồng}} mỗi tháng kể từ ngày 01/12/2026.
Điều 2. Trưởng phòng Tổng hợp, Kế toán trưởng và bà {{Customer|Ứng Hoài Thương}} chịu trách nhiệm thi hành.
Nơi nhận: như Điều 2; lưu VT.
TỔNG GIÁM ĐỐC
{{Customer|Khúc Đình Mẫn}}""",
"tuyen_dung": """NHẬN XÉT PHỎNG VẤN VÒNG 2
Ứng viên: {{Customer|Jenny Phạm (Phạm Thảo Như)}}, vị trí Product Manager
Email {{Email|thaonhu.pm@hey.com}}
- Đang nhận {{Income|2.800 USD net}}, kỳ vọng {{Income|3.500 USD}}.
- Trao đổi thẳng thắn: đang {{Health|mang thai tháng thứ 4}}, dự sinh tháng 5 năm sau.
- Tham chiếu: {{Customer|anh Vĩ}} (sếp cũ ở Công ty Lá Phong) đánh giá tốt.
Khung lương vị trí: 60-85 triệu. Kết luận: pass.""",
"xet_nghiem": """PHIẾU KẾT QUẢ XÉT NGHIỆM
Mã BN: 26-118834
Tên BN: {{Customer|Lê Quý Phước An}} NS: {{DateOfBirth|1971}}
Chỉ định: BS {{Customer|Đồng Tâm Hảo}}
Anti-HCV: {{Health|dương tính}}
HbA1c: 5,4%
Kết luận: {{Health|nhiễm virus viêm gan C}}, {{Health|xơ hóa gan F2}}.""",
"di_chuc": """DI CHÚC
Tôi là {{Customer|Nguyễn Phúc Vĩnh Tường}}, sinh ngày {{DateOfBirth|2 tháng 1 năm 1941}}, hiện minh mẫn dù đang {{Health|ung thư đại tràng giai đoạn cuối}}.
Tôi để lại căn nhà tại {{Address|34 kiệt 52 Hàn Thuyên, phường Thuận Thành, TP Huế}} cho con gái {{Customer|Nguyễn Phúc Diễm Hằng}}; sổ tiết kiệm 600 triệu đồng tại Agribank chia đều cho các cháu.
Người làm chứng: {{Customer|Trần Thế Xương Minh}}, {{Customer|bác Cả Đệ}}.""",
"am_doanh_nghiep": """BÁO CÁO TÀI CHÍNH 9 THÁNG
Doanh thu thuần đạt 1.284 tỷ đồng, tăng 9,3%. Lợi nhuận sau thuế 87,6 tỷ đồng.
Công ty Cổ phần Thủy sản Minh Hải khai trương kho lạnh tại 15 Lê Hồng Phong, TP Cà Mau.
Hệ thống Bệnh viện Hoàn Mỹ là đối tác khám sức khỏe cho 1.200 lao động. Thu nhập bình quân toàn ngành khoảng 9 triệu đồng.
Số tài khoản công ty và mã hợp đồng khung HĐ-5567/2026 không thay đổi.""",
"am_y_te": """PHÒNG BỆNH SỐT XUẤT HUYẾT
Sốt xuất huyết do muỗi vằn truyền. Người mắc có thể sốt cao đột ngột, đau đầu, phát ban.
Người có bệnh nền như đái tháo đường hoặc suy thận dễ diễn tiến nặng. Cần diệt lăng quăng, ngủ màn.
Khi sốt quá 2 ngày, hãy đến Trung tâm Y tế gần nhất. Đường dây nóng Bộ Y tế: 1900 9095.""",
"am_tuyen_dung": """CÔNG TY TNHH GIÀY VIỆT NHẬT TUYỂN DỤNG
- 50 công nhân may, thu nhập 9-13 triệu đồng/tháng
- 02 kế toán tổng hợp, lương thỏa thuận
Quyền lợi: BHXH, khám sức khỏe hằng năm, thưởng tháng 13.
Nộp hồ sơ tại cổng số 2, KCN Amata, Biên Hòa.""",
}

# Second set: written after the pilot model was inspected on DOCS and before the final training; scored once, at the end.
TEST = {
"bao_lanh_vien_phi": """GIẤY CAM KẾT BẢO LÃNH VIỆN PHÍ
Tôi là {{Customer|Hàng Thị Nết}}, CCCD {{IdentityNumber|096184007755}}, là con gái của bệnh nhân {{Customer|HÀNG VĂN CHƠN}} (giường 12, khoa Ngoại thần kinh).
Cha tôi nhập viện ngày 03/08/2026 do {{Health|xuất huyết dưới nhện}}, kèm {{Health|tăng men tim}}. Bệnh viện Đa khoa Trung ương Cần Thơ đã tạm thu 15.000.000 đồng.
Gia đình tôi buôn bán nhỏ, mỗi tháng được chừng {{Income|9 triệu}}, xin được đóng dần. Liên lạc: {{Phone|0939.018.226}}.""",
"slack": """@all: {{Customer|Quách Gia Bảo}} xin WFH từ thứ 2 vì {{Health|sốt siêu vi}}, ai có task gấp ping Bảo trên Slack nha.
Còn {{Customer|chị Diệp}} team QA {{Health|vừa sảy thai}}, mọi người thông cảm đừng giao việc, tháng này chị vẫn nhận đủ {{Income|22tr5}}.
Budget sự kiện 80 triệu đã duyệt.""",
"kk_thu_nhap": """BẢN KÊ KHAI TÀI SẢN, THU NHẬP
Người kê khai: {{Customer|Viên Quốc Trị}}, sinh ngày {{DateOfBirth|19/8/1972}}, Phó Chánh Văn phòng
Vợ: {{Customer|Châu Ngọc Sương}}, giáo viên trường THCS Lê Lợi
Tổng thu nhập trong năm của người kê khai: {{Income|286.400.000 đồng}}; của vợ: {{Income|154 triệu đồng}}
Nhà ở: 01 căn tại {{Address|số 77 đường 3 Tháng 2, phường Hưng Lợi, quận Ninh Kiều}}; giá trị kê khai 3,2 tỷ đồng.
Xe ô tô Toyota Vios, giá mua 540 triệu đồng.""",
"hoc_ba": """NHẬN XÉT CUỐI KỲ
Học sinh: {{Customer|Nông Ích Đạt}} - lớp 8A3 - sinh ngày {{DateOfBirth|07.10.2012}}
Em ngoan, học lực khá. Em {{Health|bị hen suyễn}} nên được miễn chạy bền. Từ tháng 11 em có biểu hiện {{Health|trầm cảm nhẹ}} sau khi bố mẹ ly thân.
Phụ huynh: bà {{Customer|Lô Thị Dìn}}, điện thoại {{Phone|0372 665 190}}.
GVCN: cô {{Customer|Bế Thu Hiền}}. Mức đóng quỹ lớp 300.000 đồng/học kỳ.""",
"bang_tuyen_sinh": """Họ và tên;Năm sinh;SĐT phụ huynh;Đối tượng ưu tiên
{{Customer|Ksor H'Bli}};{{DateOfBirth|2008}};{{Phone|0353221009}};con mồ côi
{{Customer|Trà Văn Sĩ}};{{DateOfBirth|2008}};{{Phone|0866709451}};{{Health|khuyết tật vận động tay trái}}
{{Customer|Lại Minh Nhật}};{{DateOfBirth|2009}};{{Phone|0917340088}};không""",
"email_bhyt": """Chào anh/chị BHXH quận 10,
Tôi tên {{Customer|Đàm Vĩnh Phúc}}, email {{Email|phucdv1980@zoho.com}}. Tôi đi mổ {{Health|thoát vị rốn}} hồi tháng 6 tại BV Nhân dân 115, hóa đơn 23.870.000đ nhưng chưa được thanh toán.
Tôi đang hưởng trợ cấp thất nghiệp {{Income|5,4 triệu/tháng}}, rất mong sớm nhận tiền. STK: {{BankAccount|0441 0009 87654}} VCB.
Cảm ơn.""",
"canh_sat": """BIÊN BẢN GHI LỜI KHAI
Người khai: {{Customer|Mùa A Sử}}, sinh {{DateOfBirth|1990}}, HKTT: {{Address|bản Tà Số, xã Chiềng Hắc, huyện Mộc Châu}}.
Hỏi: Anh có quan hệ thế nào với {{Customer|Vừ Thị Mỉ}}?
Đáp: Mỉ là vợ tôi. Hôm đó tôi {{Health|say rượu}} nên không nhớ. Mỉ bị {{Health|gãy hai xương sườn}}, đang nằm ở Trung tâm Y tế huyện.
Hỏi: Anh làm gì, thu nhập ra sao?
Đáp: Tôi làm thuê, ngày được {{Income|hai trăm năm mươi nghìn}}.""",
"gioi_thieu_kh": """Trích yếu: Giới thiệu khách hàng VIP
KH {{Customer|MADAM TÔN NỮ TỊNH VÂN}}, chủ chuỗi spa Lá Sen (doanh thu 48 tỷ/năm), số dư tiền gửi 12 tỷ.
Lưu ý khi tiếp: KH {{Health|dị ứng phấn hoa}}, không cắm hoa tươi trong phòng.
Đầu mối: thư ký {{Customer|Mỹ Duyên}}, {{Email|duyen.vp@lasenspa.vn}}""",
"am_hop_dong": """HỢP ĐỒNG NGUYÊN TẮC SỐ 45/2026
Bên A: Công ty CP Bao bì Tân Tiến. Bên B: Công ty TNHH Giấy Sài Gòn.
Giá trị dự kiến: 6.800.000.000 đồng. Thanh toán trong 45 ngày. Phạt chậm 0,05%/ngày.
Địa điểm giao hàng: Lô C7 KCN Vĩnh Lộc. Bảo hành 12 tháng. Nghỉ lễ theo quy định Nhà nước.""",
"am_cam_nang": """CẨM NANG PHỤC HỒI SAU ĐỘT QUỴ
Người bệnh đột quỵ thường yếu liệt nửa người, khó nuốt. Nên tập vật lý trị liệu ngày 2 lần.
Chi phí một đợt phục hồi khoảng 8-12 triệu đồng, được BHYT chi trả 80%.
Cần kiểm soát huyết áp, đường huyết và bỏ thuốc lá.""",
}

MARK = re.compile(r"\{\{(\w+)\|(.*?)\}\}", re.S)


# Third set: English. CVs and technical texts where words like "model", "health check" or "income statement" are not personal data,
# plus English texts where health and income are. Written after users reported AI and degree names masked as Health in an English CV.
ENGLISH = {
"cv_ai_engineer": """{{Customer|Tran Bao Ngoc}}
AI Engineer Intern | Ho Chi Minh City, Vietnam | {{Phone|+84 912 446 018}} | {{Email|ngoc.tran.ai@vidu.dev}} | github.com/ngoctranai | Available from 10 Jan 2027
Summary
Final-year Robotics and AI Engineering student who turns AI models into working software. Has taken models through the whole cycle: annotating data,
training and evaluating detectors, optimising and deploying them on edge hardware, and building the Python backend and web tools around them.
Education
University of Technology (HCMUT) — B.Eng., Robot and Artificial Intelligence | Expected June 2027
Relevant coursework: machine learning, computer vision, deep learning, data structures, embedded systems.
Experience
Computer Vision Intern, Sao Viet Robotics (Jun 2026 – Sep 2026)
Built a defect detector with YOLOv8, reached 0.91 mAP; quantised it to INT8 and ran it at 42 FPS on a Jetson Orin Nano.
Wrote a FastAPI service with health checks, Prometheus metrics and Docker deployment.
Projects
Model health dashboard: tracks data drift and accuracy decay of models in production.
Skills: Python, PyTorch, ONNX, TensorRT, OpenCV, FastAPI, Docker, Git, Linux. Languages: Vietnamese (native), English (IELTS 7.0).""",
"cv_accountant": """CURRICULUM VITAE
Name: {{Customer|Lam Hoai Phuong}}    Date of birth: {{DateOfBirth|14/02/1998}}    Phone: {{Phone|0938 552 107}}
Objective: Senior accountant role in a manufacturing company.
Experience: Prepared monthly income statements, balance sheets and cash-flow reports for a company with revenue of 1,200 billion VND.
Reduced closing time from 10 to 6 working days. Managed accounts payable, VAT returns and corporate income tax filings.
Education: Bachelor of Accounting, University of Economics, GPA 3.6/4.0. Certificates: ACCA (F1–F9), Excel for Finance.""",
"tech_spec": """Service health and model monitoring — design note
The /health endpoint returns 200 when the model server, the queue and the database are reachable. Health checks run every 10 seconds.
The model registry keeps each model version with its training data hash and evaluation report. A model is promoted when its F1 score beats the current one.
Income forecasting module: the regression model predicts monthly store income from footfall and weather; error is reported as MAPE.
Owner: platform team. Review: every sprint.""",
"medical_leave_en": """Dear HR team,
I am {{Customer|Nguyen Thi Thu Ha}}, software engineer in the payments team. My doctor diagnosed me with {{Health|type 2 diabetes}} and {{Health|high blood pressure}} last week,
so I need two weeks of sick leave from 3 March. My current salary is {{Income|38,000,000 VND per month}}; I understand the leave is paid at 75%.
Please contact my husband, {{Customer|Pham Quoc Dat}}, at {{Phone|0903 118 562}} if you cannot reach me.""",
"insurance_claim_en": """INSURANCE CLAIM FORM
Insured person: {{Customer|Ly Minh Khoa}}, ID number {{IdentityNumber|079094003318}}
Diagnosis: {{Health|fractured left wrist}} after a traffic accident; treated at Cho Ray Hospital, 5 days inpatient.
Monthly income before the accident: {{Income|22,500,000 VND}}. Bank account for payment: {{BankAccount|0071 0029 4410}} at Vietcombank.""",
}
# the same CV as text read from a PDF: lines cut where the page column ends
ENGLISH["cv_ai_engineer_pdf"] = "\n".join(line if "{{" in line else __import__("textwrap").fill(line, 52) for line in ENGLISH["cv_ai_engineer"].split("\n"))


def load(docs: dict = DOCS) -> list[tuple[str, str, list[dict]]]:
    """[(name, text, [{"label", "text"}])] in the format eval_layers.score expects."""
    out = []
    for name, raw in docs.items():
        seen = {}
        for lb, x in MARK.findall(raw): seen.setdefault(x, lb)
        out.append((name, MARK.sub(r"\2", raw), [{"label": lb, "text": x} for x, lb in seen.items()]))
    return out


if __name__ == "__main__":
    docs = load()
    print(len(docs), "docs,", sum(len(g) for _, _, g in docs), "gold values")
