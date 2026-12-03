"""Language and settings in a real Chrome, on every page: nothing left in Vietnamese, colours, text size, Enter key, delete all.

Run: .venv/bin/python backend/scripts/prefs_check.py [URL]   (make web-serve). No AI is called.
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/"
SHOTS, FX = ROOT / "logs" / "ui", ROOT / "backend" / "fixtures"
PAGES = {"": "landing", "login": "login", "anonymize": "anonymize", "chat?assistant=echo": "chat", "dpo": "dpo"}
# visible text and labels with Vietnamese letters, outside documents and messages (translate="no") and the sample on the landing page
LEFT = r"""() => { const VI = /[ăâđêôơưàáảãạèéẻẽẹìíỉĩịòóỏõọùúủũụỳýỷỹỵấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]/i, out = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  for (let n = w.currentNode; n; n = w.nextNode()) {
    const el = n.nodeType === 3 ? n.parentElement : n;
    if (!el.checkVisibility() || el.closest('.lang, #convTitle, .conv')) continue;  // titles are the user's words
    if (n.nodeType === 3) { if (el.translate && !/^(SCRIPT|STYLE)$/.test(el.tagName) && VI.test(n.data)) out.push(n.data.trim()); }
    else for (const a of ['title', 'aria-label', 'placeholder']) if (VI.test(el.getAttribute(a) ?? '')) out.push(a + ': ' + el.getAttribute(a));
  }
  if (VI.test(document.title)) out.push('title: ' + document.title);
  return out.filter((s) => s !== 'Trần Minh Khoa'); }"""
TEXTS = "() => [...document.body.querySelectorAll('*')].filter((e) => e.checkVisibility() && !e.closest('#status, .paper, #scanWarn')).flatMap((e) => [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data.trim())).filter(Boolean)"
# the entrance animations (the landing headline starts hidden on purpose) have ended; endless and scroll-linked ones never do
SETTLED = """() => Promise.all(document.getAnimations().filter((a) => a.timeline instanceof DocumentTimeline && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished))"""
CONTRAST = r"""() => { const rgb = (s) => { const c = document.createElement('canvas').getContext('2d'); c.fillStyle = s; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data]; };
  const lum = (c) => { const f = c.slice(0, 3).map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const bgOf = (el) => { for (; el; el = el.parentElement) { const c = rgb(getComputedStyle(el).backgroundColor); if (c[3] > 250) return c; } return [255, 255, 255, 255]; };
  const bad = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (!el.checkVisibility() || ![...el.childNodes].some((n) => n.nodeType === 3 && n.data.trim()) || el.closest('.sr, .sr-only, :disabled') || getComputedStyle(el).visibility !== 'visible') continue;
    const [a, b] = [lum(rgb(getComputedStyle(el).color)), lum(bgOf(el))], r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (r < 4) bad.push(r.toFixed(1) + ' ' + el.tagName + '.' + el.className + ' ' + el.textContent.trim().slice(0, 30));
  }
  return bad; }"""


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx = pw.chromium.launch(channel="chrome", args=["--disable-gpu"]).new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
        ctx.add_init_script("try { localStorage.setItem('veilguard-gpu-guide-hide', '1'); } catch {}")
        p, errors, asked = ctx.new_page(), [], []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda d: (asked.append(d.message), d.accept()))

        def settings(pick):
            p.locator("[data-settings]").first.click()
            expect(p.locator("#settingsDlg")).to_be_visible()
            p.locator(f"#settingsDlg label:has(input{pick})").click()
            p.locator("#settingsDlg .set-foot .done-btn").click()

        # the switch is on every page, works at once both ways, and the choice follows to the other pages
        for path, name in PAGES.items():
            p.goto(URL + path)
            p.wait_for_timeout(1500)
            if name == "login":  # Login is always English; other pages keep the language preference.
                expect(p.locator("html")).to_have_attribute("lang", "en")
                assert not p.evaluate(LEFT), (name, p.evaluate(LEFT))
                continue
            switch = p.locator("[data-tools] .lang").first
            switch.get_by_text("VIE", exact=True).click()
            p.wait_for_timeout(300)
            before = p.evaluate(TEXTS)
            switch.get_by_text("ENG", exact=True).click()
            p.wait_for_timeout(300)
            assert not p.evaluate(LEFT), (name, p.evaluate(LEFT))
            switch.get_by_text("VIE", exact=True).click()
            p.wait_for_timeout(300)
            assert p.evaluate(TEXTS) == before, (name, "not the same Vietnamese text after switching back", set(before) ^ set(p.evaluate(TEXTS)))
            switch.get_by_text("ENG", exact=True).click()
        p.goto(URL)
        expect(p.locator("h1")).to_contain_text("Use AI on your documents")

        # a whole English session: status, review, document panel, answer, blocked file, deleting
        p.goto(URL + "chat?assistant=echo")
        expect(p.locator("#status")).to_contain_text("Ready", timeout=120_000)
        p.click("#statusPill")
        p.wait_for_timeout(300)
        assert not p.evaluate(LEFT), ("status", p.evaluate(LEFT))
        p.screenshot(path=SHOTS / "15-status-en.png")
        p.keyboard.press("Escape")
        p.set_input_files("#fileInput", FX / "scan_giay_xac_nhan.pdf")
        expect(p.locator("#reviewDlg")).to_be_visible(timeout=60_000)
        expect(p.locator('mark.ent[data-src~="ner"]').first).to_be_visible(timeout=60_000)
        p.wait_for_timeout(600)
        assert not p.evaluate(LEFT), ("review", p.evaluate(LEFT))
        expect(p.locator("#origView")).to_contain_text("Họ và tên: ")  # the document itself is never translated
        p.screenshot(path=SHOTS / "15-review-en.png")
        p.locator("#layerFilters button").first.click()
        p.wait_for_timeout(400)
        assert not p.evaluate(LEFT), ("simulation", p.evaluate(LEFT))
        p.locator("#layerFilters button").first.click()
        p.click("#confirmReview")
        p.click("#attachChip .open-doc")
        expect(p.locator("#docView")).to_contain_text("Họ và tên: ")
        p.fill("#input", "Tóm tắt")
        p.keyboard.press("Enter")
        expect(p.locator(".msg.ai").last.locator(".reveal")).to_be_visible(timeout=60_000)
        p.wait_for_timeout(300)
        expect(p.locator(".msg.user .bubble").last).to_have_text("Tóm tắt")
        assert not p.evaluate(LEFT), ("chat", p.evaluate(LEFT))
        p.locator(".msg.ai").last.locator(".reveal").click()
        p.click("#inspectorBtn")
        p.wait_for_timeout(300)
        assert not p.evaluate(LEFT), ("inspector", p.evaluate(LEFT))
        p.screenshot(path=SHOTS / "15-chat-en.png")
        p.set_input_files("#fileInput", FX / "scan_khong_doc_duoc.pdf")
        expect(p.locator("#blockedReason")).to_contain_text("No text could be read", timeout=60_000)
        assert not p.evaluate(LEFT), ("blocked", p.evaluate(LEFT))
        p.click("#blockedDlg button")
        # Ctrl+Enter to send
        settings("[value=ctrl]")
        n = p.locator(".msg.user").count()
        p.fill("#input", "một")
        p.keyboard.press("Enter")
        p.keyboard.type("hai")
        assert p.input_value("#input") == "một\nhai" and p.locator(".msg.user").count() == n
        p.keyboard.press("Control+Enter")
        expect(p.locator(".msg.user")).to_have_count(n + 1)
        expect(p.locator(".msg.ai").last.locator(".reveal")).to_be_visible(timeout=60_000)
        # delete all conversations
        p.click("#newChat")
        p.locator("[data-settings]").first.click()
        p.click("#clearConvs")
        assert asked[-1].startswith("Delete all 2 conversations"), asked
        p.locator("#settingsDlg .set-foot .done-btn").click()
        expect(p.locator("#convList .conv")).to_have_count(1)
        assert "Tóm tắt" not in p.evaluate("() => localStorage.getItem('veilguard.convs')")

        # colours and text size: kept on every page, readable in the dark, no sideways scrolling at the largest size on a phone
        base = p.evaluate("() => parseFloat(getComputedStyle(document.querySelector('#input')).fontSize)")
        settings("[value=dark]")
        settings('[value="130"]')
        assert p.evaluate("() => parseFloat(getComputedStyle(document.querySelector('#input')).fontSize)") > base * 1.25
        settings('[value="100"]')
        for path, name in PAGES.items():
            p.goto(URL + path)
            p.wait_for_timeout(1200)
            p.evaluate(SETTLED)
            assert p.evaluate("() => document.documentElement.dataset.theme") == "dark"
            r, g, b = map(int, re.findall(r"\d+", p.evaluate("() => getComputedStyle(document.body).backgroundColor"))[:3])
            assert max(r, g, b) < 60, (name, r, g, b)
            assert not p.evaluate(CONTRAST), (name, p.evaluate(CONTRAST))
            p.screenshot(path=SHOTS / f"15-dark-{name}.png")
            if name == "login":  # no settings button on the login page (Veily card, English only)
                continue
            p.locator("[data-settings]").first.click()
            assert not p.evaluate(CONTRAST), (name, "settings", p.evaluate(CONTRAST))
            p.screenshot(path=SHOTS / f"15-settings-{name}.png")
            p.keyboard.press("Escape")
        p.set_viewport_size({"width": 360, "height": 780})
        p.goto(URL)
        settings('[value="130"]')
        for path, name in PAGES.items():
            p.goto(URL + path)
            p.wait_for_timeout(600)
            assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), (name, "scrolls sideways")
            p.screenshot(path=SHOTS / f"15-phone-130-{name}.png")
        # "system" follows the machine; a fresh browser starts in Vietnamese, system colours
        p2 = ctx.browser.new_context(color_scheme="dark").new_page()
        p2.goto(URL)
        assert p2.evaluate("() => [document.documentElement.lang, document.documentElement.dataset.theme]") == ["vi", "dark"]
        p2.emulate_media(color_scheme="light")
        expect(p2.locator("html")).to_have_attribute("data-theme", "light")
        assert not errors, errors
    print("prefs check passed")


if __name__ == "__main__":
    main()
