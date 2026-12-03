"""One-page user guide (Vietnamese PDF): screenshots of the real chat UI with the controls to use boxed in red.

Needs `make dev` running (server mode: full detection, no GPU in Chrome). The account check is stubbed in this
Chrome only. Output: docs/huong-dan-su-dung.pdf (shots in logs/guide/).
Run: .venv/bin/python backend/scripts/user_guide.py [URL]
"""
import base64
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/chat?api=server"
SHOTS, OUT = ROOT / "logs" / "guide", ROOT / "docs" / "huong-dan-su-dung.pdf"
FILE = ROOT / "backend" / "fixtures" / "hop_dong_tin_dung.pdf"

BOX = """([sel, n, pad]) => {
  const el = document.querySelector(sel), r = el.getBoundingClientRect(), d = document.createElement('div');
  d.className = 'guide-box';
  d.style.cssText = `position:fixed;z-index:2147483647;pointer-events:none;border:4px solid #e11d48;border-radius:12px;
    left:${r.left - pad}px;top:${r.top - pad}px;width:${r.width + 2 * pad}px;height:${r.height + 2 * pad}px`;
  if (n) d.innerHTML = `<b style="position:absolute;top:-16px;left:-16px;width:30px;height:30px;border-radius:50%;background:#e11d48;
    color:#fff;font:700 17px/30px sans-serif;text-align:center">${n}</b>`;
  (el.closest('dialog[open]') || document.body).append(d);  // a modal dialog sits above any z-index
}"""


def shot(page, name, boxes):
    """boxes: (selector, badge number or '', padding px); the boxes go away after the screenshot."""
    for sel, n, pad in boxes:
        page.evaluate(BOX, [sel, n, pad])
    path = SHOTS / f"{name}.png"
    page.screenshot(path=path)
    page.evaluate("() => document.querySelectorAll('.guide-box').forEach((d) => d.remove())")
    return base64.b64encode(path.read_bytes()).decode()


STEPS = [
    ("Gửi file", "Bấm <b>kẹp giấy</b> <i>(1)</i> hoặc kéo thả file vào khung chat. Nhận PDF, Word, Excel, PowerPoint, ảnh, bản scan, TXT, CSV."),
    ("Kiểm tra", "Bên trái là bản gốc, chữ tô màu sẽ bị che. <b>Bấm</b> vào chữ để bỏ che, <b>bôi đen</b> để che thêm <i>(1)</i>. "
                 "Bên phải là bản AI sẽ nhận. Xong bấm <b>Gửi bản đã ẩn danh</b> <i>(2)</i>."),
    ("Hỏi AI", "File hiện nhãn <b>đã ẩn</b> <i>(1)</i>. Gõ câu hỏi rồi Enter <i>(2)</i>. "
               "Nút <b>Dữ liệu gửi cho AI</b> <i>(3)</i> cho xem đúng những gì AI nhận được."),
    ("Đọc trả lời", "AI chỉ thấy nhãn như <code>[Customer_1]</code>. Bấm <b>Hiện dữ liệu thật</b> <i>(1)</i> để đọc với tên, số thật: "
                    "việc này làm ngay trên máy bạn."),
]


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    imgs = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-gpu"])
        ctx = browser.new_context(viewport={"width": 1024, "height": 840}, device_scale_factor=2)
        ctx.add_init_script("try { localStorage.setItem('veilguard-gpu-guide-hide', '1'); } catch {}")
        ctx.route("**/api/me", lambda r: r.fulfill(json={"required": True, "username": "ban"}))
        page = ctx.new_page()
        page.goto(URL)
        expect(page.locator("#status")).to_contain_text("deep", timeout=30_000)
        imgs.append(shot(page, "1-attach", [("#attachBtn", "1", 6)]))

        page.set_input_files("#fileInput", FILE)
        expect(page.locator("#reviewDlg")).to_be_visible(timeout=60_000)
        expect(page.locator("#deepBar")).to_contain_text("Đã phân tích ngữ cảnh", timeout=300_000)
        imgs.append(shot(page, "2-review", [("#origView", "1", 4), ("#confirmReview", "2", 6)]))

        page.click("#confirmReview")
        expect(page.locator("#attachChip")).to_contain_text("đã ẩn")
        page.fill("#input", "Tóm tắt hợp đồng này giúp tôi")
        imgs.append(shot(page, "3-ask", [("#attachChip", "1", 4), ("#input", "2", 8), ("#inspectorBtn", "3", 6)]))

        page.keyboard.press("Enter")
        ai = page.locator(".msg.ai").last
        expect(ai.locator(".reveal")).to_be_visible(timeout=180_000)
        imgs.append(shot(page, "4-reveal", [(".msg.ai .reveal", "1", 6)]))

        steps = "".join(f'<section><h2><span>{i}</span>{t}</h2><p>{d}</p><img src="data:image/png;base64,{b}"></section>'
                        for i, ((t, d), b) in enumerate(zip(STEPS, imgs), 1))
        doc = ctx.new_page()
        doc.set_content(f"""<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><style>
          @page {{ size: A4; margin: 11mm 12mm 9mm; }}
          body {{ font: 10.5pt/1.4 "Be Vietnam Pro", "Segoe UI", Arial, sans-serif; color: #1f2937; margin: 0; }}
          header {{ display: flex; align-items: baseline; gap: 10px; border-bottom: 2px solid #6d28d9; padding-bottom: 4px; }}
          h1 {{ font-size: 19pt; margin: 0; color: #4c1d95; }}
          header p {{ margin: 0; color: #6b7280; }}
          .intro {{ margin: 6px 0 8px; }}
          main {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px 14px; }}
          h2 {{ font-size: 12pt; margin: 0 0 2px; display: flex; align-items: center; gap: 6px; }}
          h2 span {{ background: #6d28d9; color: #fff; border-radius: 50%; width: 20px; height: 20px; font-size: 10.5pt;
                     display: inline-flex; align-items: center; justify-content: center; }}
          section p {{ margin: 0 0 4px; min-height: 4.2em; }}
          i {{ color: #e11d48; font-style: normal; font-weight: 700; }}
          img {{ width: 100%; border: 1px solid #d1d5db; border-radius: 6px; }}
          footer {{ margin-top: 8px; padding: 6px 10px; background: #f5f3ff; border-radius: 6px; font-size: 9.5pt; }}
          footer p {{ margin: 2px 0; }}
        </style>
        <header><h1>VeilGuard: hướng dẫn nhanh</h1><p>veilguard.pages.dev</p></header>
        <p class="intro">VeilGuard che thông tin nhạy cảm (tên, CCCD, số điện thoại, tài khoản, bệnh án…) trong tài liệu
          <b>ngay trên máy bạn</b>, rồi mới gửi bản đã che cho AI. Mở trang, <b>đăng nhập</b>, bấm <b>Ẩn danh với chatbot</b> và làm theo 4 bước:</p>
        <main>{steps}</main>
        <footer>
          <p><b>Chỉ cần file đã che, không chat?</b> Ở trang chủ chọn <b>Ẩn danh tài liệu</b>, chọn file, kiểm tra như bước 2, rồi <b>Tải về</b> (PDF, Word, Excel, TXT…).</p>
          <p><b>Lần đầu mở</b> trình duyệt tải model AI về máy (vài phút), những lần sau mở nhanh. Nên dùng Chrome hoặc Edge bản mới.</p>
          <p><b>Nếu bị chặn</b> (file scan quá mờ, có mật khẩu…): VeilGuard không gửi gì cả. Hãy dùng file rõ hơn.</p>
        </footer></html>""")
        doc.pdf(path=OUT, format="A4", print_background=True)
        browser.close()
    print(f"{OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
