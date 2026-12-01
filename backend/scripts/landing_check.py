"""Landing page check: screenshots at 1440 / 390 px, no horizontal overflow, no clipped text, no AI art, stable demo frame.

Run: .venv/bin/python backend/scripts/landing_check.py [URL]   (needs `make web-serve`); screenshots in logs/ui/landing-*.png
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

SHOTS = Path(__file__).resolve().parents[2] / "logs" / "ui"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/"
RAW = ["Trần Minh Khoa", "079090012345", "0912 345 678", "0123 4567 8910", "28.500.000", "hen suyễn", "anh Khoa"]
OVERFLOW = """() => { const w = document.documentElement.clientWidth, bad = [];
  for (const el of document.querySelectorAll('body *:not(.sr):not(input)')) { const r = el.getBoundingClientRect();
    if (r.width && (r.right > w + .5 || r.left < -.5)) bad.push('off screen: ' + el.tagName + '.' + el.className);
    if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== 'inline') bad.push('text overflow: ' + el.tagName + '.' + el.className); }
  return bad; }"""

# Vietnamese letters outside the sample person's name and the language switch itself
VIETNAMESE = """() => { const out = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const t = w.currentNode, s = t.data.trim();
    if (/[ăâđêôơưàáảãạèéẻẽẹìíỉĩịòóỏõọùúủũụỳýỷỹỵấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]/i.test(s) && !t.parentElement.closest('.lang') && t.parentElement.checkVisibility()) out.push(s); }
  return out.filter((s) => s !== 'Trần Minh Khoa'); }"""


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        for width in (1440, 1024, 768, 390, 320):
            page = b.new_page(viewport={"width": width, "height": 900})
            errors, requests = [], []
            page.on("console", lambda m: m.type in ("error", "warning") and errors.append(m.text))
            page.on("request", lambda r: requests.append(r.url))
            page.goto(URL)
            page.evaluate("() => document.fonts.ready.then(() => true)")
            page.locator("#demo").scroll_into_view_if_needed()
            paper = page.locator(".paper")
            assert "079090012345" in paper.inner_text(), "starts on the original"
            height = page.locator("#demo").bounding_box()["height"]
            page.evaluate("() => scrollTo(0, 0)")
            page.screenshot(path=SHOTS / f"landing-{width}-raw.png", full_page=True)
            page.locator("#demo").scroll_into_view_if_needed()
            expect(page.locator("#demo")).to_have_class("demo sent", timeout=8000)  # plays by itself
            page.wait_for_timeout(400)
            text = paper.inner_text()
            assert not [v for v in RAW if v in text], text
            assert text.count("[TEN_1]") == 2 and "[CCCD_1]" in text and "[THU_NHAP_1]" in text
            moved = abs(page.locator("#demo").bounding_box()["height"] - height)
            assert moved <= 1 or width < 390, f"{width}px: the frame changes height by {moved}px"
            assert not page.evaluate(OVERFLOW), f"{width}px: {page.evaluate(OVERFLOW)}"
            assert page.locator("img").count() == 1, "the logo is the only image"
            assert all(u.startswith(URL) for u in requests), requests
            page.evaluate("() => scrollTo(0, 0)")
            page.screenshot(path=SHOTS / f"landing-{width}.png", full_page=True)
            page.get_by_text("Bản gốc", exact=True).click()
            expect(paper).to_contain_text("079090012345")
            assert not errors, errors
            page.close()
            # English: everything is translated, the frame keeps its step, the choice is remembered
            page = b.new_page(viewport={"width": width, "height": 900})
            page.goto(URL)
            page.locator("header").get_by_text("ENG", exact=True).click()
            expect(page.locator("html")).to_have_attribute("lang", "en")
            left = page.evaluate(VIETNAMESE)
            assert not left, f"not translated: {left}"
            page.get_by_text("Sent to AI", exact=True).click()
            expect(page.locator(".paper")).to_contain_text("[INCOME_1]", timeout=5000)
            page.wait_for_timeout(600)
            assert not [v for v in RAW + ["chronic asthma"] if v in page.locator(".paper").inner_text()]
            page.locator("header").get_by_text("VIE", exact=True).click()
            expect(page.locator(".paper")).to_contain_text("[THU_NHAP_1]")
            expect(page.locator("h1")).to_contain_text("Gửi tài liệu cho AI")
            page.locator("header").get_by_text("ENG", exact=True).click()
            page.reload()
            expect(page.locator("h1")).to_contain_text("Use AI on your documents")
            expect(page).to_have_title(re.compile("without exposing"))
            assert not page.evaluate(OVERFLOW), f"{width}px en: {page.evaluate(OVERFLOW)}"
            page.screenshot(path=SHOTS / f"landing-{width}-en.png", full_page=True)
            page.close()
        # reduced motion: nothing moves by itself, the switch still works at once
        page = b.new_context(reduced_motion="reduce", viewport={"width": 1440, "height": 900}).new_page()
        page.goto(URL)
        page.wait_for_timeout(3500)
        expect(page.locator(".paper")).to_contain_text("079090012345")
        page.get_by_text("Bản gửi cho AI", exact=True).click()
        expect(page.locator(".paper")).not_to_contain_text("079090012345", timeout=300)
        # keyboard: the switch is a radio group
        page.locator("input[value=sent]").focus()
        page.keyboard.press("ArrowLeft")
        expect(page.locator(".paper")).to_contain_text("079090012345")
        b.close()
    print("landing check passed")


if __name__ == "__main__":
    main()
