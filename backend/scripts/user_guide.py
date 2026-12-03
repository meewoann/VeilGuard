"""One-page user guide (Vietnamese PDF): screenshots of the real UI with the controls to use boxed in red.

Needs `make dev` running (server mode: full detection, no GPU in Chrome). The account check is stubbed in this
Chrome only, nothing logs in. Output: docs/huong-dan-su-dung.pdf (shots in logs/guide/).
Run: .venv/bin/python backend/scripts/user_guide.py [SITE]
"""
import base64
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
SHOTS, OUT = ROOT / "logs" / "guide", ROOT / "docs" / "huong-dan-su-dung.pdf"
FILE = ROOT / "backend" / "fixtures" / "hop_dong_tin_dung.pdf"

BOX = """([sel, n, pad]) => {
  const el = document.querySelector(sel), r = el.getBoundingClientRect(), d = document.createElement('div');
  d.className = 'guide-box';
  d.style.cssText = `position:fixed;z-index:2147483647;pointer-events:none;border:4px solid #e11d48;border-radius:12px;
    left:${r.left - pad}px;top:${r.top - pad}px;width:${r.width + 2 * pad}px;height:${r.height + 2 * pad}px`;
  if (n) d.innerHTML = `<b style="all:initial;position:absolute;top:-17px;left:-17px;width:32px;height:32px;border-radius:50%;background:#e11d48;
    color:#fff;font:700 18px/32px sans-serif;text-align:center">${n}</b>`;
  (el.closest('dialog[open]') || document.body).append(d);  // a modal dialog sits above any z-index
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
    for sel, n, pad in boxes:
        page.evaluate(BOX, [sel, n, pad])
    path = SHOTS / f"{name}.png"
    page.screenshot(path=path, clip=clip)
    page.evaluate("() => document.querySelectorAll('.guide-box').forEach((d) => d.remove())")
    return base64.b64encode(path.read_bytes()).decode()


STEPS = [
    ("Đăng nhập", "Mở <b>veilguard.pages.dev</b>, nhập tài khoản được cấp <i>(1)</i>. Chưa có thì bấm xin cấp tài khoản."),
    ("Gửi file", "Vào <b>Ẩn danh với chatbot</b>, bấm <b>kẹp giấy</b> <i>(1)</i> hoặc kéo thả file: PDF, Word, Excel, PowerPoint, ảnh, scan…"),
    ("Kiểm tra", "Chữ tô màu <i>(1)</i> sẽ bị che, bên phải là bản AI nhận. Bấm vào chữ để bỏ che. Xong bấm <b>Gửi bản đã ẩn danh</b> <i>(2)</i>."),
    ("Tự che thêm", "Thấy chỗ nào chưa che? <b>Bôi đen</b> nó <i>(1)</i>, chọn nhãn rồi bấm <b>Ẩn thêm</b> <i>(2)</i>."),
    ("Hỏi AI", "Gõ câu hỏi, Enter <i>(1)</i>. <b>Xem dữ liệu gửi đi</b> <i>(2)</i> cho thấy đúng những gì AI nhận."),
    ("Bấm từ đã che", "Mở tài liệu đã ẩn <i>(1)</i>, bấm một từ <i>(2)</i>: nhãn của nó vào khung chat <i>(3)</i>, hỏi AI về đúng người, đúng số đó."),
    ("Xem dữ liệu thật", "AI chỉ thấy nhãn <code>[Customer_1]</code>. Bấm <b>Hiện dữ liệu thật</b> <i>(1)</i>: điền lại ngay trên máy bạn."),
    ("Dùng AI bạn thích", "Chọn <b>API của tôi</b> <i>(1)</i>, nhập nhà cung cấp, key, model <i>(2)</i>, bấm <b>Thử kết nối</b>. Vẫn chỉ gửi bản đã che."),
    ("Chỉ ẩn danh", "Không cần chat: trang chủ, <b>Ẩn danh tài liệu</b>. Chọn file, kiểm tra, rồi <b>Tải về</b> <i>(1)</i> PDF, Word, Excel…"),
]


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    imgs = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-gpu"])
        ctx = browser.new_context(viewport={"width": 1024, "height": 760}, device_scale_factor=2)
        ctx.add_init_script("try { localStorage.setItem('veilguard-gpu-guide-hide', '1'); } catch {}")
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
        expect(page.locator("#deepBar")).to_contain_text("Đã phân tích ngữ cảnh", timeout=300_000)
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
        expect(page.locator("#attachChip")).to_contain_text("đã ẩn")
        page.fill("#input", "Tóm tắt hợp đồng này giúp tôi")
        imgs.append(shot(page, "5-ask", [("#input", "1", 8), ("#inspectorBtn", "2", 6)]))

        page.click("#attachChip .open-doc")
        token = page.locator('#docView .m [data-ph="[Customer_1]"]').first
        expect(token).to_be_visible()
        page.fill("#input", "")
        token.click()
        page.keyboard.type("có rủi ro gì không?")
        token.evaluate("el => el.id = 'guideTok'")
        imgs.append(shot(page, "6-token", [("#attachChip .open-doc", "1", 4), ("#guideTok", "2", 6), ("#input", "3", 8)]))

        page.keyboard.press("Enter")
        expect(page.locator(".msg.ai").last.locator(".reveal")).to_be_visible(timeout=180_000)
        page.click("#closeDoc")
        imgs.append(shot(page, "7-reveal", [(".msg.ai:last-of-type .reveal", "1", 6)]))

        page.goto(f"{SITE}/chat")  # the AI settings exist in the browser build only (the public one)
        page.select_option("#modelPick", "own")
        expect(page.locator("#ownBox")).to_be_visible()
        page.select_option("#ownPreset", index=1)
        imgs.append(shot(page, "8-own-api", [("#provider", "1", 6), ("#ownBox", "2", 6)]))
        page.keyboard.press("Escape")

        page.goto(f"{SITE}/anonymize?api=server")
        expect(page.locator("#status")).to_contain_text("deep", timeout=30_000)
        page.set_input_files("#fileInput", FILE)
        expect(page.locator("#reviewDlg")).to_be_visible(timeout=60_000)
        expect(page.locator("#deepBar")).to_contain_text("Đã phân tích ngữ cảnh", timeout=300_000)
        page.click("#confirmReview")
        expect(page.locator("#resultView")).to_contain_text("[IdentityNumber_1]")
        imgs.append(shot(page, "9-anonymize", [("#saveResult", "1", 6)]))

        steps = "".join(f'<section><h2><span>{i}</span>{t}</h2><p>{d}</p><img src="data:image/png;base64,{b}"></section>'
                        for i, ((t, d), b) in enumerate(zip(STEPS, imgs), 1))
        doc = ctx.new_page()
        doc.set_content(f"""<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><style>
          @page {{ size: A4; margin: 9mm 10mm 8mm; }}
          body {{ font: 9pt/1.38 "Be Vietnam Pro", "Segoe UI", Arial, sans-serif; color: #173c50; margin: 0; }}
          header {{ background: linear-gradient(120deg, #dff1f4, #e3edfb); border-radius: 14px; padding: 10px 16px; }}
          h1 {{ font-size: 18pt; margin: 0; color: #0b6577; letter-spacing: -.02em; }}
          header p {{ margin: 3px 0 0; color: #4f5a61; }}
          main {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 8px; }}
          section {{ background: #f3f8f8; border: 1px solid #d5e8ec; border-radius: 12px; padding: 8px 9px 9px; }}
          h2 {{ font-size: 10.5pt; margin: 0 0 3px; display: flex; align-items: center; gap: 6px; color: #173c50; }}
          h2 span {{ background: #0b6577; color: #fff; border-radius: 50%; width: 19px; height: 19px; font-size: 9pt; flex: none;
                     display: inline-flex; align-items: center; justify-content: center; }}
          section p {{ margin: 0 0 5px; min-height: 3.9em; }}
          i {{ color: #e11d48; font-style: normal; font-weight: 700; }}
          code {{ background: #d9eafb; border-radius: 4px; padding: 0 3px; font-size: 8pt; }}
          img {{ width: 100%; border: 1px solid #cfe1e6; border-radius: 8px; background: #fff; }}
          footer {{ margin-top: 8px; padding: 7px 14px; background: #e3edfb; border-radius: 12px; }}
          footer p {{ margin: 1px 0; }}
        </style>
        <header><h1>VeilGuard · hướng dẫn nhanh</h1>
          <p>Che tên, CCCD, số điện thoại, tài khoản, bệnh án… trong tài liệu <b>ngay trên máy bạn</b>, rồi mới gửi bản đã che cho AI.
          Chỗ khoanh <i>đỏ</i> là chỗ cần bấm.</p></header>
        <main>{steps}</main>
        <footer>
          <p><b>Lần đầu mở</b>, trình duyệt tải AI về máy (vài phút), lần sau mở nhanh. Dùng Chrome hoặc Edge bản mới.
          <b>Nếu bị chặn</b> (scan quá mờ, file có mật khẩu…), VeilGuard không gửi gì cả: hãy dùng file rõ hơn.</p>
        </footer></html>""")
        doc.pdf(path=OUT, format="A4", print_background=True)
        browser.close()
    print(f"{OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
