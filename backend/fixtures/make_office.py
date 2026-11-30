"""Fake Word/Excel/PowerPoint/text files next to the PDF fixtures (same fake people), with the corners that lose or
duplicate text when they are read naively. Called by make_fixtures.build()."""
import zipfile
from pathlib import Path

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def rels(*items) -> str:
    return HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
        f'<Relationship Id="rId{i}" Type="{t if t.startswith("http") else REL + "/" + t}" Target="{target}"{extra}/>' for i, (t, target, extra) in enumerate(items, 1)) + "</Relationships>"


def types(**parts) -> str:
    base = "application/vnd.openxmlformats-officedocument."
    return HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>' + "".join(
        f'<Override PartName="/{k}" ContentType="{v if "/" in v else base + v + "+xml"}"/>' for k, v in parts.items()) + "</Types>"


def save(path: Path, parts: dict):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)


def p(*runs, ppr="") -> str:
    out = "".join(r if r.startswith("<") else f'<w:r><w:t xml:space="preserve">{r}</w:t></w:r>' for r in runs)
    return f"<w:p>{ppr}{out}</w:p>"


def docx(path: Path):
    cell = lambda *ps: "<w:tc><w:tcPr><w:tcW w:w=\"3000\" w:type=\"dxa\"/></w:tcPr>" + "".join(ps) + "</w:tc>"
    body = "".join([
        p("ĐƠN ĐỀ NGHỊ TRỢ CẤP", ppr='<w:pPr><w:pStyle w:val="Heading1"/><w:tabs><w:tab w:val="left" w:pos="720"/></w:tabs></w:pPr>'),
        p("Tôi là ", '<w:r><w:rPr><w:b/></w:rPr><w:t>Đặng </w:t></w:r>', '<w:r><w:rPr><w:b/><w:i/></w:rPr><w:t xml:space="preserve">Thùy </w:t></w:r>', "<w:r><w:t>Linh</w:t></w:r>", ", sinh ngày 09/08/1991.", "<w:r><w:tab/><w:t>CCCD:\u00a003119\u200b1004455</w:t><w:br/><w:t>Điện thoại: 0936 552 118 &amp; email linh.dt91@gmail.com</w:t></w:r>"),
        p('<w:del w:id="1" w:author="Ngô Bí Mật" w:date="2026-01-01T00:00:00Z"><w:r><w:delText>Chữ đã xoá: Hoàng Văn Cũ</w:delText></w:r></w:del>', '<w:ins w:id="2" w:author="Ngô Bí Mật" w:date="2026-01-01T00:00:00Z"><w:r><w:t>Tôi đang điều trị viêm khớp dạng thấp.</w:t></w:r></w:ins>'),
        "<w:tbl><w:tblPr><w:tblW w:w=\"0\" w:type=\"auto\"/></w:tblPr><w:tblGrid><w:gridCol w:w=\"3000\"/><w:gridCol w:w=\"3000\"/></w:tblGrid><w:tr>" + cell(p("Mục")) + cell(p("Nội dung")) + "</w:tr><w:tr>" + cell(p("Địa chỉ")) + cell(p("Số 8 ngõ 15 phố Lò Đúc,"), p("phường Phạm Đình Hổ, Hà Nội")) + "</w:tr><w:tr>" + cell(p("Thu nhập")) + cell(p("6.500.000 đồng/tháng")) + "</w:tr></w:tbl>",
        p('<w:r><w:br w:type="page"/></w:r>', "Trang hai: chị Linh cam đoan lời khai là đúng."),
        p('<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:pict><w:txbxContent>' + p("Hộp chữ: liên hệ ông Đặng\u00a0Thành Đô") + "</w:txbxContent></w:pict></mc:Choice><mc:Fallback><w:pict><w:txbxContent>" + p("Hộp chữ: liên hệ ông Đặng Thành Đô") + "</w:txbxContent></w:pict></mc:Fallback></mc:AlternateContent></w:r>"),
        p('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>HYPERLINK "mailto:an.danh@bi-mat.vn"</w:instrText></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>', '<w:bookmarkStart w:id="0" w:name="Dang_Thuy_Linh"/><w:bookmarkEnd w:id="0"/>', '<w:hyperlink r:id="rId4"><w:r><w:t>gửi mail</w:t></w:r></w:hyperlink>', '<w:r><w:commentReference w:id="5"/></w:r>'),
        '<w:sectPr><w:headerReference w:type="default" r:id="rId1"/></w:sectPr>'])
    save(path, {
        "[Content_Types].xml": types(**{"word/document.xml": "wordprocessingml.document.main", "word/header1.xml": "wordprocessingml.header", "word/footnotes.xml": "wordprocessingml.footnotes", "word/comments.xml": "wordprocessingml.comments", "docProps/core.xml": "application/vnd.openxmlformats-package.core-properties+xml"}),
        "_rels/.rels": rels(("officeDocument", "word/document.xml", ""), ("http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml", "")),
        "docProps/core.xml": HEAD + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>Đặng Thùy Linh</dc:creator></cp:coreProperties>',
        "word/_rels/document.xml.rels": rels(("header", "header1.xml", ""), ("footnotes", "footnotes.xml", ""), ("comments", "comments.xml", ""), ("hyperlink", "mailto:linh.dt91@gmail.com", ' TargetMode="External"')),
        "word/document.xml": f"{HEAD}<w:document {W}><w:body>{body}</w:body></w:document>",
        "word/header1.xml": f"{HEAD}<w:hdr {W}>{p('Hồ sơ của Đặng Thùy Linh')}</w:hdr>",
        "word/footnotes.xml": f'{HEAD}<w:footnotes {W}><w:footnote w:id="2">{p("Xác nhận: 0912 004 455")}</w:footnote></w:footnotes>',
        "word/comments.xml": f'{HEAD}<w:comments {W}><w:comment w:id="5" w:author="Ngô Bí Mật">{p("Nhớ gọi ông Đô")}</w:comment></w:comments>',
    })


def xlsx(path: Path):
    ss = ["Họ tên", "Ngày sinh", "CCCD", "Lương", "Ghi chú", "Trần Gia Bách", None, "Điều trị\ngan nhiễm mỡ", "Phạm Thu Cúc"]
    si = "".join("<si><r><t>Nghiêm </t></r><r><rPr><b/></rPr><t>Văn Khải</t></r><rPh sb=\"0\" eb=\"1\"><t>phien am</t></rPh></si>" if s is None else f"<si><t>{s}</t></si>" for s in ss)
    rows = ['<row r="1">' + "".join(f'<c r="{c}1" t="s"><v>{i}</v></c>' for i, c in enumerate("ABCDE")) + "</row>",
            '<row r="2"><c r="A2" t="s"><v>5</v></c><c r="B2" s="1"><v>32945</v></c><c r="C2" s="2"><v>1090012346</v></c><c r="D2"><v>28500000</v></c><c r="E2" t="s"><v>7</v></c></row>',
            '<row r="3"><c r="A3" t="s"><v>6</v></c><c r="C3"><v>3.4088007789E10</v></c><c r="D3" t="str"><f>"19.200.000"&amp;" đồng"</f><v>19.200.000 đồng</v></c><c r="F3" t="b"><v>1</v></c></row>',
            '<row r="5"><c r="A5" t="inlineStr"><is><t>SĐT: 0905 111 222</t></is></c></row>']
    sheet2 = '<row r="1"><c r="B1" t="s"><v>8</v></c><c r="C1" s="3"><v>33000.5</v></c></row>'
    sheet = lambda r: f"{HEAD}<worksheet {S}><sheetData>{r}</sheetData></worksheet>"
    save(path, {
        "[Content_Types].xml": types(**{"xl/workbook.xml": "spreadsheetml.sheet.main", "xl/worksheets/sheet1.xml": "spreadsheetml.worksheet", "xl/worksheets/sheet2.xml": "spreadsheetml.worksheet", "xl/sharedStrings.xml": "spreadsheetml.sharedStrings", "xl/styles.xml": "spreadsheetml.styles"}),
        "_rels/.rels": rels(("officeDocument", "xl/workbook.xml", "")),
        "xl/workbook.xml": f'{HEAD}<workbook {S}><sheets><sheet name="Nhân sự" sheetId="1" r:id="rId1"/><sheet name="Ẩn" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": rels(("worksheet", "worksheets/sheet1.xml", ""), ("worksheet", "worksheets/sheet2.xml", ""), ("sharedStrings", "sharedStrings.xml", ""), ("styles", "styles.xml", "")),
        "xl/worksheets/sheet1.xml": sheet("".join(rows)), "xl/worksheets/sheet2.xml": sheet(sheet2),
        "xl/sharedStrings.xml": f"{HEAD}<sst {S}>{si}</sst>",
        "xl/styles.xml": f'{HEAD}<styleSheet {S}><numFmts count="2"><numFmt numFmtId="164" formatCode="000000000000"/><numFmt numFmtId="165" formatCode="[$-42A]dd\\/mm\\/yyyy;@"/></numFmts><cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/></cellXfs></styleSheet>',
    })


def pptx(path: Path):
    ap = lambda t: f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>"
    slide = lambda root, body: f"{HEAD}<p:{root} {P}><p:cSld><p:spTree><p:sp><p:txBody>{body}</p:txBody></p:sp></p:spTree></p:cSld></p:{root}>"
    table = "<a:tbl><a:tr>" + "".join(f"<a:tc><a:txBody>{ap(t)}</a:txBody></a:tc>" for t in ("Giám đốc", "Lý Hải Yến")) + "</a:tr></a:tbl>"
    parts = {"[Content_Types].xml": types(**{"ppt/presentation.xml": "presentationml.presentation.main"}), "_rels/.rels": rels(("officeDocument", "ppt/presentation.xml", "")),
             "ppt/presentation.xml": f"{HEAD}<p:presentation {P}/>", "ppt/slides/slide1.xml": slide("sld", ap("BÁO CÁO NHÂN SỰ") + ap("Người lập: Cao Minh Trí, SĐT 0977 123 450")),
             "ppt/slides/slide10.xml": slide("sld", ap("Trang cuối: email tri.cao@congty.vn")), "ppt/slides/slide2.xml": slide("sld", table), "ppt/notesSlides/notesSlide1.xml": slide("notes", ap("Nhắc anh Trí nộp giấy khám"))}
    save(path, parts)


def build(out: Path):
    docx(out / "don_tro_cap.docx")
    xlsx(out / "bang_nhan_su.xlsx")
    pptx(out / "bao_cao.pptx")
    (out / "khach_hang.csv").write_bytes("\ufeffho_ten,ngay_sinh,dien_thoai\r\nNgô Thị Bưởi,ngày sinh: 02/03/1985,0988 221 334\r\n".encode())
    (out / "ghi_chu.txt").write_bytes("Gặp bà Phan Thị Sen, CCCD 025178003344, số điện thoại 0345.678.912.\nHẹn lại thứ 5.".encode("utf-16"))
    with zipfile.ZipFile(out / "khong_phai_office.zip", "w") as z:
        z.writestr("a.txt", "Nguyễn Văn A")
    save(out / "bom.docx", {"word/document.xml": f'{HEAD}<!DOCTYPE x [<!ENTITY a "b">]><w:document {W}><w:body>{p("&a;")}</w:body></w:document>'})
    save(out / "chi_co_anh.docx", {"word/document.xml": f"{HEAD}<w:document {W}><w:body>{p()}</w:body></w:document>", "word/media/image1.png": b"\x89PNG"})
