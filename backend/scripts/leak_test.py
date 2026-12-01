"""Leak test for the chat proxy: canary values must never be in anything this site sends, only [Label_N] tokens.

Serves dist/ with `wrangler pages dev`, drives Chrome (no GPU: NER + rules, or rules alone) and intercepts /api/chat,
so nothing reaches a provider and no key is needed. Every other request is scanned too (URL, headers, body).
Run: make test-leak   (one command; needs `make setup-web` and requirements-dev.txt)
"""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "fixtures"))
from make_fixtures import images_pdf, scanned, write_pdf  # noqa: E402

PORT = 8793
URL = f"http://127.0.0.1:{PORT}/chat"
CODE = "leak-test-code"
# fake people and numbers, not used in any fixture
NAMES = ["Lương Thị Bích Thảo", "ĐẶNG QUỐC KHÁNH"]
NUMBERS = {"CCCD": "038195007421", "CCCD 2": "079088012963", "SĐT": "0968 412 735", "STK": "1903 5577 8821 04", "SĐT 2": "0345.908.127"}
EMAIL = "bichthao.canary@vidu.com.vn"
MANUAL = "hen phế quản mạn tính"  # no detector is asked to find this one: the user marks it by hand
DOC = [
    "ĐƠN ĐỀ NGHỊ VAY VỐN", "",
    f"Người đề nghị: {NAMES[0]}", f"CCCD số {NUMBERS['CCCD']} do Cục Cảnh sát cấp ngày 12/04/2021.",
    f"Điện thoại: {NUMBERS['SĐT']}. Email: {EMAIL}", f"Số tài khoản: {NUMBERS['STK']} tại Vietcombank.", "",
    f"Người bảo lãnh: ông {NAMES[1]}, CCCD {NUMBERS['CCCD 2']}, điện thoại {NUMBERS['SĐT 2']}.", "",
    f"Bà {NAMES[0]} có tiền sử {MANUAL}.", f"Ông {NAMES[1]} cam kết trả nợ thay cho bà {NAMES[0]}.",
]


def leaks(blob: str, manual=False) -> list[str]:
    """Canaries present in blob: names/emails ignoring case and accent composition, numbers ignoring separators."""
    flat = unicodedata.normalize("NFC", blob).lower()
    digits = re.sub(r"[\s.\-]", "", flat)
    found = [k for k, v in NUMBERS.items() if re.sub(r"\D", "", v) in digits]
    found += [v for v in [EMAIL] if v in flat]
    found += [n for n in NAMES if n.lower() in flat or " ".join(n.lower().split()[1:]) in flat]
    if manual and MANUAL in flat:
        found.append(MANUAL)
    return found


def digit_runs(blob: str) -> list[str]:
    """Parts of canary numbers: OCR may misread one digit, the others must not go out either."""
    digits = re.sub(r"[\s.\-]", "", blob)
    return [v[i:i + 6] for v in (re.sub(r"\D", "", v) for v in NUMBERS.values()) for i in range(len(v) - 5) if v[i:i + 6] in digits]


def serve(tmp: str):
    env = {**os.environ, "PATH": f"{ROOT}/.tools/node/bin:{os.environ['PATH']}", "CI": "1", "WRANGLER_SEND_METRICS": "false"}
    p = subprocess.Popen(["npx", "wrangler", "pages", "dev", "dist", "--ip", "127.0.0.1", "--port", str(PORT), "--inspector-port", str(PORT + 100), "--persist-to", tmp],
                         cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(120):
        try:
            urllib.request.urlopen(URL, timeout=2)
            return p
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("wrangler did not start")


class Tab:
    def __init__(self, browser, block_models=False):
        self.ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        self.sent, self.other, self.fail_code_once = [], [], False
        self.page = p = self.ctx.new_page()
        p.on("request", lambda r: self.other.append(f"{r.url} {json.dumps(r.headers)} {r.post_data or ''}"))
        p.route("**/api/me", lambda r: r.fulfill(json={"required": True, "username": "tester"}))  # the login itself: ui_smoke, test-proxy
        p.route("**/api/chat", self.proxy)
        if block_models:
            p.route(re.compile(r"/models/|huggingface\.co/|\.hf\.co/"), lambda r: r.abort())
        p.goto(URL)
        expect(p.locator("#status")).to_contain_text("Chạy trên máy bạn", timeout=30_000)
        expect(p.locator("#gpuDlg")).to_be_visible()
        p.click("#gpuDlg form button")

    def proxy(self, route):
        req = route.request
        if self.fail_code_once or req.headers.get("x-access-code") != CODE:
            self.fail_code_once = False
            return route.fulfill(status=401, json={"error": "bad_code", "message": "sai mã"})
        self.sent.append(req.post_data)
        token = (re.findall(r"\[Customer_\d+\]", req.post_data) or ["bạn"])[0]
        lines = [{"type": "provider", "name": "Groq", "model": "gpt-oss-120b"}, {"type": "delta", "text": f"Người vay là {token}."},
                 {"type": "done", "truncated": False}]
        route.fulfill(status=200, content_type="application/x-ndjson", body="".join(json.dumps(e) + "\n" for e in lines))

    def attach(self, pdf, wait_ner):
        p = self.page
        p.set_input_files("#fileInput", pdf)
        expect(p.locator("#reviewDlg")).to_be_visible(timeout=20_000)
        if wait_ner:
            expect(p.locator('mark.ent[data-src~="ner"]').first).to_be_visible(timeout=120_000)
        expect(p.locator("#reviewWarn")).to_contain_text("Chưa quét sâu")

    def mark_by_hand(self, text):
        p = self.page
        p.evaluate("""(t) => {
          const el = [...document.querySelectorAll('#origView span[data-s]')].find((s) => s.textContent.includes(t)), n = el.firstChild, i = n.data.indexOf(t);
          const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + t.length);
          const s = getSelection(); s.removeAllRanges(); s.addRange(r);
          document.querySelector('#origView').dispatchEvent(new MouseEvent('mouseup', {bubbles: true}));
        }""", text)
        p.click("#addBtn")
        expect(p.locator("#previewView")).not_to_contain_text(text)

    def confirm(self):
        self.page.click("#confirmReview")
        expect(self.page.locator("#attachChip")).to_contain_text("đã ẩn")

    def ask(self, text, code=None):
        p, n = self.page, len(self.sent)
        p.fill("#input", text)
        p.keyboard.press("Enter")
        if code:
            expect(p.locator("#codeDlg")).to_be_visible(timeout=20_000)
            p.fill("#codeInput", code)
            p.keyboard.press("Enter")
        if code in (None, CODE):
            expect(p.locator(".msg.ai").last.locator(".reveal")).to_be_visible(timeout=30_000)
            assert len(self.sent) == n + 1, "exactly one request per message"


def main():
    assert len(leaks("\n".join(DOC), manual=True)) == len(NAMES) + len(NUMBERS) + 2, "the detector itself must see every canary"
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        pdf = Path(tmp) / "don_vay.pdf"
        write_pdf(pdf, DOC)
        scan = Path(tmp) / "ban_scan.pdf"
        server = serve(tmp)
        try:
            browser = pw.chromium.launch(channel="chrome", args=["--disable-gpu"])
            # 1. NER + rules, hand-marked passage, wrong code then right code
            t = Tab(browser)
            p = t.page
            t.attach(pdf, wait_ner=True)
            t.mark_by_hand(MANUAL)
            t.confirm()
            expect(p.locator("#scanWarn")).to_contain_text("Chưa quét sâu")
            t.ask(f"Tóm tắt đơn của {NAMES[0]}, số {NUMBERS['CCCD']} giúp tôi", code="sai-ma")
            expect(p.locator("#codeError")).to_be_visible()
            assert not t.sent and p.evaluate("sessionStorage.getItem('veilguard.code')") is None
            p.fill("#codeInput", CODE)
            p.keyboard.press("Enter")
            ai = p.locator(".msg.ai").last
            expect(ai.locator(".reveal")).to_be_visible(timeout=30_000)
            assert p.evaluate("sessionStorage.getItem('veilguard.code')") == CODE
            expect(ai.locator(".who")).to_contain_text("Groq · gpt-oss-120b")
            expect(ai).to_contain_text("[Customer_")
            ai.locator(".reveal").click()
            expect(ai).to_contain_text(re.compile("|".join(NAMES), re.I))  # restored here, on this machine
            # 2. typed values: same ones in other shapes, upper case, without the document around them
            t.ask(f"Gọi {NUMBERS['SĐT'].replace(' ', '')} hay {NUMBERS['SĐT 2'].replace('.', ' ')} thì gặp {NAMES[0].upper()}?")
            t.ask(f"Chuyển vào stk {NUMBERS['STK'].replace(' ', '')}, báo qua {EMAIL}, người nhận {NAMES[1]}")
            body = json.loads(t.sent[0])
            assert body["scan"] == "fast" and set(body) == {"scan", "messages"}, body.keys()
            assert re.search(r"\[IdentityNumber_\d+\]", t.sent[0]) and re.search(r"\[Customer_\d+\]", t.sent[0])
            found = [leaks(b, manual=True) for b in t.sent] + [leaks(o, manual=True) for o in t.other]
            assert not any(found), f"LEAK (NER + rules): {found}"
            print(f"NER + rules: {len(t.sent)} chat payloads and {len(t.other)} requests, 0 canary")
            # 2a. masked words clicked into the message (document panel: masked side and original side), a real name typed next to them
            p.click(".msg.user .open-doc")
            for sel in (".m [data-ph^='[Customer_']", ".o mark[data-ph^='[IdentityNumber_']", ".o mark[data-ph^='[Customer_']"):
                p.locator(f"#docView {sel}").first.click()
            p.keyboard.type(f"có quen {NAMES[1]} không")
            tokens = re.findall(r"\[\w+_\d+\]", p.input_value("#input"))
            assert len(tokens) == 3, tokens
            p.keyboard.press("Enter")
            expect(p.locator(".msg.ai").last.locator(".reveal")).to_be_visible(timeout=30_000)
            last = json.loads(t.sent[-1])["messages"][-1]["content"]
            assert last.startswith(" ".join(tokens) + " có quen [Customer_"), last
            assert not leaks(t.sent[-1], manual=True) and not any(leaks(o, manual=True) for o in t.other), "LEAK (clicked words)"
            print("clicked words: placeholders only, 0 canary")
            p.click("#closeDoc")
            # 2b. the same document as a scan: read by OCR here, no canary and no large part of a number leaves
            images_pdf(scan, [(scanned(DOC, angle=1.2), "JPEG", "")])
            n = len(t.sent)
            t.attach(scan, wait_ner=True)
            expect(p.locator("#warnBox")).to_contain_text("OCR")
            t.mark_by_hand(MANUAL)
            t.confirm()
            t.ask("Tóm tắt bản scan này")
            found = [leaks(b, manual=True) + digit_runs(b) for b in t.sent[n:]] + [leaks(o, manual=True) for o in t.other]
            assert not any(found), f"LEAK (scan): {found}"
            assert re.search(r"\[IdentityNumber_\d+\]", t.sent[-1]) and re.search(r"\[Phone_\d+\]", t.sent[-1])
            print("scan (OCR): 0 canary")
            # 3. while the LLM downloads: progress + "wait, then send"; it sends by itself once deep is done
            p.evaluate("cfg = {...cfg, llm: 'loading', llm_loadable: true, progress: {llm: {loaded: 1e9, total: 4e9}}}; renderScanWarn()")
            expect(p.locator("#scanWarn progress")).to_have_attribute("value", "25")
            p.fill("#input", "Cảm ơn")
            p.click("#waitSend")
            expect(p.locator("#waitSend")).to_have_attribute("aria-pressed", "true")
            n = len(t.sent)
            p.wait_for_timeout(500)
            assert len(t.sent) == n, "must not send while waiting"
            p.evaluate("cfg = {...cfg, llm: 'ready'}; renderScanWarn()")
            expect(p.locator("#scanWarn")).to_be_hidden()
            expect(p.locator(".msg.user").last).to_contain_text("Cảm ơn")
            p.wait_for_timeout(1500)
            assert len(t.sent) == n + 1
            # 3b. same in the review dialog: "wait" confirms by itself when the deep result lands (deep scan stubbed, no GPU here)
            p.evaluate("""() => { cfg = {...cfg, llm: 'loading', llm_loadable: true}; const scan = api.scan;
              api.scan = async (f, mode, c, s) => { const d = await scan(f, 'fast', c, s); if (mode !== 'deep') return d;
                await new Promise((r) => { window.landDeep = r; }); return {...d, mode: 'deep'}; }; }""")
            t.attach(pdf, wait_ner=True)
            p.click("#waitDeep")
            expect(p.locator("#waitDeep")).to_have_attribute("aria-pressed", "true")
            p.wait_for_timeout(2500)
            expect(p.locator("#reviewDlg")).to_be_visible()
            p.evaluate("window.landDeep()")
            expect(p.locator("#reviewDlg")).to_be_hidden()
            expect(p.locator("#attachChip")).to_contain_text("Quét sâu")
            p.click("#attachChip button[aria-label]")
            # 4. out of messages: clear error, text and nothing else lost
            p.unroute("**/api/chat")
            p.route("**/api/chat", lambda r: r.fulfill(status=429, headers={"retry-after": "600"}, json={"error": "rate_limited", "message": "Đã hết lượt chat trong giờ này, hãy thử lại sau"}))
            p.fill("#input", "Còn lượt không?")
            p.keyboard.press("Enter")
            expect(p.locator(".msg.ai").last).to_contain_text("Đã hết lượt chat trong giờ này, hãy thử lại sau (khoảng 10 phút nữa)")
            expect(p.locator("#input")).to_have_value("Còn lượt không?")
            t.ctx.close()

            # 5. no model at all (download blocked): the document is refused (rules miss names), typed chat still works
            t = Tab(browser, block_models=True)
            t.attach(pdf, wait_ner=False)
            expect(t.page.locator("#reviewWarn")).to_contain_text("tên người")
            t.confirm()
            t.page.fill("#input", "Tóm tắt giúp tôi")
            t.page.keyboard.press("Enter")
            expect(t.page.locator(".msg.ai").last).to_contain_text("NER")
            expect(t.page.locator("#attachChip")).to_contain_text("đã ẩn")  # the file is back in the composer
            assert not t.sent, "a document without NER must not leave"
            t.page.click("#attachChip button[aria-label]")
            t.ask(f"CCCD {NUMBERS['CCCD']}, gọi {NUMBERS['SĐT']}", code=CODE)
            assert json.loads(t.sent[0])["scan"] == "rules"
            found = [leaks(b) for b in t.sent] + [leaks(o) for o in t.other]
            assert not any(found), f"LEAK (rules only): {found}"
            print(f"no model: document refused, {len(t.sent)} typed message sent, 0 canary")
            t.ctx.close()
        finally:
            os.killpg(server.pid, signal.SIGTERM)
    print("leak test passed")


if __name__ == "__main__":
    main()
