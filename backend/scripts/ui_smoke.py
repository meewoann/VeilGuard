"""Drive the real UI in headless Chrome through the 3-minute demo script and screenshot each step.

Needs a running server (`make dev`) and `.venv/bin/pip install -r backend/requirements-dev.txt`.
Run: .venv/bin/python backend/scripts/ui_smoke.py [http://127.0.0.1:8000]
Screenshots go to logs/ui/ (gitignored).
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FX = ROOT / "backend" / "fixtures"
SHOTS = ROOT / "logs" / "ui"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: m.type == "error" and errors.append(f"console: {m.text}"))
        page.goto(URL)
        expect(page.locator("#status")).to_contain_text("deep: NER + Qwen3-4B + rules", timeout=10_000)
        page.screenshot(path=SHOTS / "1-welcome.png")

        # 1. upload -> fast results immediately, deep results later
        page.set_input_files("#fileInput", FX / "hop_dong_tin_dung.pdf")
        dlg = page.locator("#reviewDlg")
        expect(dlg).to_be_visible(timeout=10_000)
        expect(page.locator('mark.ent.lb-IdentityNumber[data-badge*="📏"]').first).to_be_visible()
        expect(page.locator('mark.ent.lb-Customer[data-badge*="🤖"]').first).to_be_visible()
        expect(page.locator("#deepBar")).to_contain_text("đang phân tích")
        page.screenshot(path=SHOTS / "2-review-fast.png")
        expect(page.locator("#deepBar")).to_contain_text("Đã phân tích ngữ cảnh", timeout=120_000)
        health = page.locator('mark.ent.lb-Health[data-badge*="🧠"]')
        expect(health).to_have_count(1)
        expect(page.locator("#previewView")).to_contain_text("[Health_1]")
        expect(page.locator("#previewView")).not_to_contain_text("viêm gan B")
        page.screenshot(path=SHOTS / "3-review-deep.png")

        # 2. switch the LLM layer off -> health/income would leak, sending is disabled
        page.click('#layerFilters button[data-layer="llm"]')
        expect(page.locator("mark.ent.lb-Health.leak")).to_have_count(1)
        expect(page.locator("#previewView")).to_contain_text("viêm gan B")
        expect(page.locator("#confirmReview")).to_be_disabled()
        page.screenshot(path=SHOTS / "4-simulate-no-llm.png")
        page.click('#layerFilters button[data-layer="llm"]')
        expect(page.locator("#previewView")).not_to_contain_text("viêm gan B")

        # 3. send the masked version + a question; reveal real values locally
        page.click("#confirmReview")
        expect(page.locator("#attachChip")).to_contain_text("đã ẩn")
        page.fill("#input", "Tóm tắt hợp đồng, bên vay có rủi ro sức khỏe gì không?")
        page.keyboard.press("Enter")
        ai = page.locator(".msg.ai").last
        expect(ai.locator(".reveal")).to_be_visible(timeout=60_000)
        expect(ai).to_contain_text("[Customer_1]")
        expect(ai).to_contain_text("[Health_1]")
        expect(ai).not_to_contain_text("viêm gan B")
        page.screenshot(path=SHOTS / "5-chat-masked.png")
        ai.locator(".reveal").click()
        expect(ai).to_contain_text("viêm gan B")
        page.screenshot(path=SHOTS / "6-chat-revealed.png")

        # 4. payload inspector is clean; a scanned PDF is blocked
        page.click("#inspectorBtn")
        expect(page.locator("#leakBanner")).to_contain_text("Không có giá trị thật nào")
        expect(page.locator("#payloadView")).not_to_contain_text("001090012345")
        page.screenshot(path=SHOTS / "7-inspector.png")
        page.set_input_files("#fileInput", FX / "scan_gia_lap.pdf")
        expect(page.locator("#blockedDlg")).to_be_visible(timeout=10_000)
        expect(page.locator("#blockedReason")).to_contain_text("scan")
        page.screenshot(path=SHOTS / "8-blocked.png")
        page.click("#blockedDlg button")

        # 5. the same person is one placeholder everywhere (titles like "bà"/"chị" are not part of the token)
        people = set(re.findall(r"\[Customer_\d+\]", page.locator("#payloadView").inner_text()))
        assert people == {"[Customer_1]", "[Customer_2]", "[Customer_3]"}, people  # borrower, guarantor, officer

        # narrow screen sanity (wait for the sidebar slide-out transition)
        page.click("#closeInspector")
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "9-mobile.png")
        browser.close()

    if errors:
        print("\n".join(errors))
        sys.exit(1)
    print(f"UI smoke passed: 4 demo steps, screenshots in {SHOTS}")


if __name__ == "__main__":
    main()
