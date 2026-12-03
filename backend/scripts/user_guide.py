"""One-page user guide PDF (Vietnamese, or English with --en): screenshots of the real UI with the controls to use boxed in red.

Needs `make dev` running (server mode: full detection, no GPU in Chrome). The account check is stubbed in this
Chrome only, nothing logs in. Output: docs/huong-dan-su-dung.pdf or docs/user-guide.pdf (shots in logs/guide/), and docs/test-files/: sample
files with fake data to try the site with, handed out with the guide (generated, not committed).
Run: .venv/bin/python backend/scripts/user_guide.py [--en] [--clean] [SITE]
--clean: shots only, without the red boxes and without the PDF (logs/guide/<lang>-clean/, for the README).
"""
import base64
import re
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
LANG = "en" if "--en" in sys.argv else "vi"
SITE = (ARGS[0] if ARGS else "http://127.0.0.1:8000").rstrip("/")
CLEAN = "--clean" in sys.argv
SHOTS = ROOT / "logs" / "guide" / (LANG + ("-clean" if CLEAN else ""))
DEEP_DONE = re.compile("Đã phân tích ngữ cảnh|Context read")
FX = ROOT / "backend" / "fixtures"
# docs/test-files zipped and uploaded by hand (Google Drive); upload again when the samples change
TEST_FILES = "https://drive.google.com/file/d/1_4YYyRBFXwGvQ9Od4WobnKrmoDWICH_W/view"
LINK = f'<a href="{TEST_FILES}">{TEST_FILES.removeprefix("https://").removesuffix("/view")}</a>'
FILE = FX / "hop_dong_tin_dung.pdf"
SAMPLES = {"hop_dong_tin_dung.pdf": None, "ho_so_nhan_su.pdf": None, "holdout_phieu_kham.pdf": "phieu_kham.pdf",
           "holdout_uy_nhiem_chi.pdf": "uy_nhiem_chi.pdf", "scan_giay_xac_nhan.pdf": None, "anh_chup.jpg": None,
           "don_tro_cap.docx": None, "bang_nhan_su.xlsx": None, "bao_cao.pptx": None, "khach_hang.csv": None, "ghi_chu.txt": None}

BOX = """([sel, n, pad]) => {
  const el = document.querySelector(sel), r = el.getBoundingClientRect(), d = document.createElement('div');
  d.className = 'guide-box';
  d.style.cssText = `position:fixed;z-index:2147483647;pointer-events:none;border:4px solid #e11d48;border-radius:12px;
    left:${r.left - pad}px;top:${r.top - pad}px;width:${r.width + 2 * pad}px;height:${r.height + 2 * pad}px`;
  if (n) d.innerHTML = `<b style="all:initial;position:absolute;top:-17px;left:-17px;width:32px;height:32px;border-radius:50%;background:#e11d48;
    color:#fff;font:700 18px/32px sans-serif;text-align:center">${n}</b>`;
  (el.closest('dialog[open], :popover-open') || document.body).append(d);  // dialogs and popovers sit above any z-index
}"""

SELECT = """(word) => {  // what a user does with the mouse: select a phrase in the original, let go
  const o = document.querySelector('#origView'), w = document.createTreeWalker(o, NodeFilter.SHOW_TEXT);
  let n; while ((n = w.nextNode()) && !n.data.includes(word));
  const i = n.data.indexOf(word), r = document.createRange();
  r.setStart(n, i); r.setEnd(n, i + word.length);
  getSelection().removeAllRanges(); getSelection().addRange(r);
  n.parentElement.scrollIntoView({block: 'center'});
  o.dispatchEvent(new MouseEvent('mouseup', {bubbles: true}));
}"""


def shot(page, name, boxes, clip=None):
    """boxes: (selector, badge number or '', padding px); the boxes go away after the screenshot."""
    for sel, n, pad in [] if CLEAN else boxes:
        page.evaluate(BOX, [sel, n, pad])
    path = SHOTS / f"{name}.png"
    page.screenshot(path=path, clip=clip)
    page.evaluate("() => document.querySelectorAll('.guide-box').forEach((d) => d.remove())")
    return base64.b64encode(path.read_bytes()).decode()


T = {
    "vi": {
        "out": "huong-dan-su-dung.pdf", "title": "VeilGuard · hướng dẫn nhanh",
        "ask": "Tóm tắt hợp đồng này giúp tôi", "follow": "có rủi ro gì không?",
        "intro": "Che tên, CCCD, số điện thoại, tài khoản, bệnh án… trong tài liệu <b>ngay trên máy bạn</b>, rồi mới gửi bản đã che cho AI. "
                 "Chỗ khoanh <i>đỏ</i> là chỗ cần bấm.",
        "dl_title": "Lần đầu dùng: tải AI về máy",
        "dl": "VeilGuard chạy AI <b>ngay trong trình duyệt</b>, nên lần đầu mở trang nó tự tải model về máy (vài phút). "
              "Theo dõi ở ô trạng thái góc dưới bên trái <i>(1)</i>: <b>Đang tải AI …%</b>, tới <b>Sẵn sàng</b> là xong; lần sau mở lại không phải tải nữa. "
              "Trong lúc tải vẫn gửi file được: có kết quả quét nhanh trước, quét sâu chạy khi AI tải xong. Nên dùng Chrome hoặc Edge bản mới, máy có GPU chạy nhanh hơn.",
        "try": f"<b>Muốn thử ngay?</b> Tải file mẫu (PDF, Word, Excel, PowerPoint, CSV, TXT, ảnh chụp, bản scan; toàn dữ liệu giả): {LINK}",
        "foot": "<b>Nếu bị chặn</b> (scan quá mờ, file có mật khẩu…), VeilGuard không gửi gì cả: hãy dùng file rõ hơn.",
        "steps": [
            ("Đăng nhập", "Mở <b>veilguard.pages.dev</b>, nhập tài khoản được cấp <i>(1)</i>. Chưa có thì bấm xin cấp tài khoản."),
            ("Gửi file", "Vào <b>Ẩn danh với chatbot</b>, bấm <b>kẹp giấy</b> <i>(1)</i> hoặc kéo thả file: PDF, Word, Excel, PowerPoint, ảnh, scan…"),
            ("Kiểm tra", "Chữ tô màu <i>(1)</i> sẽ bị che, bên phải là bản AI nhận. Bấm vào chữ để bỏ che. Xong bấm <b>Gửi bản đã ẩn danh</b> <i>(2)</i>."),
            ("Tự che thêm", "Thấy chỗ nào chưa che? <b>Bôi đen</b> nó <i>(1)</i>, chọn nhãn rồi bấm <b>Ẩn thêm</b> <i>(2)</i>."),
            ("Hỏi AI", "Gõ câu hỏi, Enter <i>(1)</i>. <b>Xem dữ liệu gửi đi</b> <i>(2)</i> cho thấy đúng những gì AI nhận."),
            ("Bấm từ đã che", "Mở tài liệu đã ẩn <i>(1)</i>, bấm một từ <i>(2)</i>: nhãn của nó vào khung chat <i>(3)</i>, hỏi AI về đúng người, đúng số đó."),
            ("Xem dữ liệu thật", "AI chỉ thấy nhãn <code>[Customer_1]</code>. Bấm <b>Hiện dữ liệu thật</b> <i>(1)</i>: điền lại ngay trên máy bạn."),
            ("Dùng AI bạn thích", "Chọn <b>API của tôi</b> <i>(1)</i>, nhập nhà cung cấp, key, model <i>(2)</i>, bấm <b>Thử kết nối</b>. Vẫn chỉ gửi bản đã che."),
            ("Chỉ ẩn danh", "Không cần chat: trang chủ, <b>Ẩn danh tài liệu</b>. Chọn file, kiểm tra, rồi <b>Tải về</b> <i>(1)</i> PDF, Word, Excel…"),
        ],
    },
    "en": {
        "out": "user-guide.pdf", "title": "VeilGuard · quick guide",
        "ask": "Summarize this contract for me", "follow": "any risks?",
        "intro": "Masks names, ID numbers, phone numbers, bank accounts, health records… in your documents <b>on your own device</b>, "
                 "and only then sends the masked version to the AI. Click where it is circled in <i>red</i>.",
        "dl_title": "First time: download the AI to your device",
        "dl": "VeilGuard runs its AI <b>inside your browser</b>, so the first time you open it, it downloads the models to your device (a few minutes). "
              "Watch the status box at the bottom left <i>(1)</i>: <b>Loading AI …%</b>, then <b>Ready</b> means done; it is not downloaded again next time. "
              "You can attach a file while it loads: the quick scan shows first, the deep scan runs once the AI is in. Use a recent Chrome or Edge; a GPU makes it faster.",
        "try": f"<b>Want to try it now?</b> Download sample files (PDF, Word, Excel, PowerPoint, CSV, TXT, photo, scan; all fake data): {LINK}",
        "foot": "<b>If a file is blocked</b> (scan too blurry, password protected…), VeilGuard sends nothing: try a clearer file.",
        "steps": [
            ("Log in", "Open <b>veilguard.pages.dev</b> and enter the account you were given <i>(1)</i>. No account? Click Request access."),
            ("Attach a file", "Choose <b>Anonymize with a chatbot</b>, click the <b>paperclip</b> <i>(1)</i> or drop a file: PDF, Word, Excel, PowerPoint, photos, scans…"),
            ("Review", "Highlighted words <i>(1)</i> will be masked; the right side is what the AI gets. Click a word to unmask it. "
                       "Then click <b>Send the anonymized version</b> <i>(2)</i>."),
            ("Mask more yourself", "Something left visible? <b>Select</b> it <i>(1)</i>, pick a label and click <b>Mask</b> <i>(2)</i>."),
            ("Ask the AI", "Type your question and press Enter <i>(1)</i>. <b>View data sent</b> <i>(2)</i> shows exactly what the AI received."),
            ("Click a masked word", "Open the masked document <i>(1)</i> and click a word <i>(2)</i>: its label goes into the message box <i>(3)</i>, "
                                    "so you can ask about that exact person or number."),
            ("See the real data", "The AI only sees labels like <code>[Customer_1]</code>. Click <b>Show real data</b> <i>(1)</i>: "
                                  "the values are filled back in on your device."),
            ("Use your favorite AI", "Pick <b>My API</b> <i>(1)</i>, enter the provider, key and model <i>(2)</i>, click <b>Test connection</b>. "
                                     "Only the masked version is sent."),
            ("Anonymize only", "No chat needed: on the home page choose <b>Anonymize a document</b>. Pick a file, review, then "
                               "<b>Download</b> <i>(1)</i> as PDF, Word, Excel…"),
        ],
    },
}[LANG]


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, FX / "make_fixtures.py"], check=True, capture_output=True)
    out_dir = ROOT / "docs" / "test-files"
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir()
    for src, dst in SAMPLES.items():
        shutil.copy(FX / src, out_dir / (dst or src))
    imgs = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-gpu"])
        ctx = browser.new_context(viewport={"width": 1024, "height": 660}, device_scale_factor=2)
        ctx.add_init_script("try { localStorage.setItem('veilguard-gpu-guide-hide', '1');"
                            f" localStorage.setItem('veilguard.prefs', JSON.stringify({{lang: '{LANG}'}})); }} catch {{}}")
        me = {"required": True, "username": None}  # logged out for the login page, then "ban"
        ctx.route("**/api/me", lambda r: r.fulfill(json=me))
        page = ctx.new_page()

        page.goto(f"{SITE}/login")
        page.fill("#username", "ban")
        page.fill("#password", "mat-khau")
        imgs.append(shot(page, "1-login", [("#loginForm", "1", 10)]))

        me["username"] = "ban"
        page.goto(f"{SITE}/chat?api=server")
        expect(page.locator("#status")).to_contain_text("deep", timeout=30_000)
        imgs.append(shot(page, "2-attach", [("#attachBtn", "1", 6)]))

        page.set_input_files("#fileInput", FILE)
        expect(page.locator("#reviewDlg")).to_be_visible(timeout=60_000)
        expect(page.locator("#deepBar")).to_contain_text(DEEP_DONE, timeout=300_000)
        imgs.append(shot(page, "3-review", [("#origView", "1", 4), ("#confirmReview", "2", 6)]))

        page.evaluate(SELECT, "Vietcombank chi nhánh Thành Công")
        expect(page.locator("#addPopover")).to_be_visible()
        page.evaluate("() => { const r = getSelection().getRangeAt(0).getBoundingClientRect(), s = document.createElement('span');"
                      "  s.id = 'guideSel'; s.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`;"
                      "  document.querySelector('#reviewDlg').append(s); }")
        box, orig = page.locator("#addPopover").bounding_box(), page.locator("#origView").bounding_box()
        imgs.append(shot(page, "4-select", [("#guideSel", "1", 4), ("#addBtn", "2", 6)],
                         clip={"x": orig["x"] - 8, "y": box["y"] - 130, "width": orig["width"] + 16, "height": 230}))
        page.evaluate("() => { document.querySelector('#guideSel').remove(); getSelection().removeAllRanges(); }")
        page.locator("#addPopover").evaluate("el => el.hidden = true")

        page.click("#confirmReview")
        expect(page.locator("#attachChip .open-doc")).to_be_visible()
        page.fill("#input", T["ask"])
        imgs.append(shot(page, "5-ask", [("#input", "1", 8), ("#inspectorBtn", "2", 6)]))

        page.click("#attachChip .open-doc")
        token = page.locator('#docView .m [data-ph="[Customer_1]"]').first
        expect(token).to_be_visible()
        page.fill("#input", "")
        token.click()
        page.keyboard.type(T["follow"])
        token.evaluate("el => el.id = 'guideTok'")
        imgs.append(shot(page, "6-token", [("#attachChip .open-doc", "1", 4), ("#guideTok", "2", 6), ("#input", "3", 8)]))

        page.keyboard.press("Enter")
        expect(page.locator(".msg.ai").last.locator(".reveal")).to_be_visible(timeout=180_000)
        page.click("#closeDoc")
        imgs.append(shot(page, "7-reveal", [(".msg.ai:last-of-type .reveal", "1", 6)]))

        page.goto(f"{SITE}/chat")  # model download and AI settings exist in the browser build only (the public one)
        pill = page.locator("#statusPill")
        expect(pill).to_contain_text(re.compile(r"\d+%"), timeout=60_000)  # the models start downloading by themselves
        box = pill.bounding_box()
        dl = shot(page, "0-download", [("#statusPill", "1", 4)],
                  clip={"x": 0, "y": box["y"] - 150, "width": page.locator("#sidebar").bounding_box()["width"], "height": box["height"] + 164})
        page.select_option("#modelPick", "own")
        expect(page.locator("#ownBox")).to_be_visible()
        page.select_option("#ownPreset", index=1)
        imgs.append(shot(page, "8-own-api", [("#provider", "1", 6), ("#ownBox", "2", 6)]))
        page.keyboard.press("Escape")

        page.goto(f"{SITE}/anonymize?api=server")
        expect(page.locator("#status")).to_contain_text("deep", timeout=30_000)
        page.set_input_files("#fileInput", FILE)
        expect(page.locator("#reviewDlg")).to_be_visible(timeout=60_000)
        expect(page.locator("#deepBar")).to_contain_text(DEEP_DONE, timeout=300_000)
        page.click("#confirmReview")
        expect(page.locator("#resultView")).to_contain_text("[IdentityNumber_1]")
        imgs.append(shot(page, "9-anonymize", [("#saveResult", "1", 6)]))
        if CLEAN:
            browser.close()
            return print(SHOTS)

        steps = "".join(f'<section><h2><span>{i}</span>{t}</h2><p>{d}</p><img src="data:image/png;base64,{b}"></section>'
                        for i, ((t, d), b) in enumerate(zip(T["steps"], imgs), 1))
        doc = ctx.new_page()
        doc.set_content(f"""<!DOCTYPE html><html lang="{LANG}"><meta charset="utf-8"><style>
          @page {{ size: A4; margin: 7mm 9mm 6mm; }}
          body {{ font: 9pt/1.38 "Be Vietnam Pro", "Segoe UI", Arial, sans-serif; color: #173c50; margin: 0; }}
          header {{ background: linear-gradient(120deg, #dff1f4, #e3edfb); border-radius: 14px; padding: 7px 14px; }}
          h1 {{ font-size: 18pt; margin: 0; color: #0b6577; letter-spacing: -.02em; }}
          header p {{ margin: 3px 0 0; color: #4f5a61; }}
          main {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin-top: 6px; }}
          section {{ background: #f3f8f8; border: 1px solid #d5e8ec; border-radius: 12px; padding: 6px 8px 7px; }}
          h2 {{ font-size: 10.5pt; margin: 0 0 3px; display: flex; align-items: center; gap: 6px; color: #173c50; }}
          h2 span {{ background: #0b6577; color: #fff; border-radius: 50%; width: 19px; height: 19px; font-size: 9pt; flex: none;
                     display: inline-flex; align-items: center; justify-content: center; }}
          section p {{ margin: 0 0 4px; }}
          .dl {{ display: grid; grid-template-columns: 1fr auto; gap: 12px; align-items: center; margin-top: 6px; background: #e3edfb; border-color: #c9dbf5; }}
          .dl p {{ min-height: 0; margin: 0; }}
          .dl img {{ height: 30mm; width: auto; }}
          i {{ color: #e11d48; font-style: normal; font-weight: 700; }}
          code {{ background: #d9eafb; border-radius: 4px; padding: 0 3px; font-size: 8pt; }}
          img {{ width: 100%; border: 1px solid #cfe1e6; border-radius: 8px; background: #fff; }}
          footer {{ margin-top: 6px; padding: 5px 14px; background: #e3edfb; border-radius: 12px; }}
          footer p {{ margin: 1px 0; }}
          a {{ color: #0b6577; font-weight: 600; }}
        </style>
        <header><h1>{T["title"]}</h1><p>{T["intro"]}</p></header>
        <section class="dl"><div><h2><span>0</span>{T["dl_title"]}</h2><p>{T["dl"]}</p></div>
          <img src="data:image/png;base64,{dl}"></section>
        <main>{steps}</main>
        <footer>
          <p>{T["try"]}</p>
          <p>{T["foot"]}</p>
        </footer></html>""")
        out = ROOT / "docs" / T["out"]
        doc.pdf(path=out, format="A4", print_background=True)
        browser.close()
    print(f"{out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
