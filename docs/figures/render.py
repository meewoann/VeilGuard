"""Render docs/figures/*.html to PNG (3840x2160, without the order prefix) for slides, and fail if any box overflows. Run: .venv/bin/python docs/figures/render.py"""
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
OVERFLOW = """[...document.querySelectorAll('.box, .tab, .lab')].filter(e => e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1)
  .map(e => e.textContent.trim().slice(0, 40))"""

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
    bad = {}
    for html in sorted(HERE.glob("*.html")):
        page.goto(html.as_uri())
        page.evaluate("document.fonts.ready")
        png = html.with_name(html.stem.split("-", 1)[1] + ".png")  # 2-pipeline.html -> pipeline.png
        page.screenshot(path=png)
        if over := page.evaluate(OVERFLOW):
            bad[html.name] = over
        print(png.name)
    browser.close()
assert not bad, f"text overflows its box: {bad}"
