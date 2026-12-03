"""Drive the real UI in Chrome through the 3-minute demo script, screenshot each step, and audit the network.

  (default)   browser-only build (`make web-serve`, http://127.0.0.1:8080): models run in this Chrome on the GPU
              (WebGPU). Needs a desktop session (DISPLAY): headless Chrome on Linux only gets a software GPU.
              Models are cached in .tools/chrome-profile, so only the first run downloads them (~4.2 GB).
  --no-gpu    same build, Chrome without any GPU: NER on the CPU (WASM), no LLM layer; checks it degrades honestly
  --server    Python backend (`make dev`, http://127.0.0.1:8000/chat?api=server), the baseline

Network audit (browser modes): every request must go to this site, the runtime CDN or the model hub, none may
carry a body, and no URL may contain a value from the test document.
Needs `.venv/bin/pip install -r backend/requirements-dev.txt`. Screenshots go to logs/ui/ (gitignored).
Run: .venv/bin/python backend/scripts/ui_smoke.py [--server | --no-gpu] [URL]
"""
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FX = ROOT / "backend" / "fixtures"
SHOTS = ROOT / "logs" / "ui"
sys.path.insert(0, str(ROOT / "backend"))
from app import docs  # noqa: E402
FLAGS = {a for a in sys.argv[1:] if a.startswith("--")}
SERVER, NO_GPU = "--server" in FLAGS, "--no-gpu" in FLAGS
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
URL = ARGS[0] if ARGS else ("http://127.0.0.1:8000/chat?api=server" if SERVER else "http://127.0.0.1:8080/chat?assistant=echo")  # make web-serve
GPU_FLAGS = ["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--ignore-gpu-blocklist", "--use-angle=vulkan",
             "--window-position=-3000,0"]
ALLOWED_HOSTS = ("cdn.jsdelivr.net", "huggingface.co", ".hf.co", ".huggingface.co")
MODEL_TIMEOUT_MS = 60 * 60_000  # first run downloads the models


def audit_network(requests: list, secrets: list[str]) -> list[str]:
    site = urlparse(URL).netloc
    bad = []
    for method, url, body in requests:
        host = urlparse(url).netloc
        if url.startswith(("blob:", "data:")):
            continue
        if host != site and not any(host == h or host.endswith(h) for h in ALLOWED_HOSTS):
            bad.append(f"request to unexpected host: {method} {url[:120]}")
        if body:
            bad.append(f"request with a body: {method} {url[:120]}")
        if any(s in url for s in secrets):
            bad.append(f"sensitive value in URL: {url[:120]}")
    return bad


def latest_build(page):
    """The service worker serves the previous build once after a change: let it update, then start from the new one."""
    page.evaluate("async () => { const r = await navigator.serviceWorker.ready; await r.update().catch(() => {}); }")
    page.wait_for_timeout(2500)
    page.reload()


def check_exports(page, secrets: list[str], formats: set[str]):
    """Every offered format downloads, reads back, holds placeholders and none of the values; the file name says nothing."""
    expect(page.locator("#saveResult")).to_be_enabled(timeout=30_000)
    offered = page.locator("#saveFormat option").evaluate_all("els => els.map((e) => e.value)")
    assert set(offered) == formats, offered
    for fmt in offered:
        page.select_option("#saveFormat", fmt)
        with page.expect_download() as dl:
            page.click("#saveResult")
        assert dl.value.suggested_filename == f"tai-lieu-an-danh.{fmt}"
        text = "\n".join(docs.extract(f"x.{fmt}", Path(dl.value.path()).read_bytes()))
        assert re.search(r"\[(IdentityNumber|Phone)_1\]", text), (fmt, text[:200])
        for s in secrets:
            assert s not in text, f"{s} in the {fmt} export"


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    errors, requests = [], []
    secrets = [g["text"] for g in json.loads((FX / "expected.json").read_text())["hop_dong_tin_dung.pdf"]]
    with sync_playwright() as p:
        if SERVER:
            ctx = p.chromium.launch(channel="chrome", headless=True).new_context(viewport={"width": 1440, "height": 900})
        else:
            profile = ROOT / ".tools" / ("chrome-profile-cpu" if NO_GPU else "chrome-profile")
            ctx = p.chromium.launch_persistent_context(
                profile, channel="chrome", headless=NO_GPU, viewport={"width": 1440, "height": 900},
                args=["--disable-gpu"] if NO_GPU else GPU_FLAGS)
        ctx.on("request", lambda r: requests.append((r.method, r.url, r.post_data_buffer)))
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: m.type == "error" and errors.append(f"console: {m.text}"))
        page.goto(URL)
        if not SERVER:  # the profile is reused (models stay cached): start from default settings and no conversations
            page.evaluate("() => Object.keys(localStorage).filter((k) => /^veilguard\\.(prefs|convs|lang)/.test(k)).forEach((k) => localStorage.removeItem(k))")
            page.reload()
            latest_build(page)
        if SERVER:
            expect(page.locator("#status")).to_contain_text("deep: NER + Qwen3-4B + rules", timeout=10_000)
        else:
            expect(page.locator("#status")).to_contain_text("Chạy trên máy bạn", timeout=30_000)
            page.evaluate("() => api.preload()")
            t = time.time()
            want = "fast: NER + rules" if NO_GPU else "deep: NER + Qwen3-0.6B + rules"
            # settled = ready, or a layer turned unavailable (then fail now, not after the download timeout)
            expect(page.locator("#status")).to_contain_text(
                re.compile(r"deep: NER \+ Qwen3-[\d.]+B \+ rules|fast: NER \+ rules|chỉ rules"), timeout=MODEL_TIMEOUT_MS)
            cfg = page.evaluate("() => api.config()")
            assert want in page.locator("#statusPop").text_content(), f"models not ready: {cfg['errors']}"
            print(f"models ready in {time.time() - t:.0f}s: {page.locator('#status').inner_text()!r}")
        if NO_GPU:  # no WebGPU: the guide opens by itself, remembers "don't show again", and stays one click away
            expect(page.locator("#gpuDlg")).to_be_visible()
            expect(page.locator("#gpuSteps code")).to_have_text("chrome://flags/#enable-vulkan")
            page.screenshot(path=SHOTS / "0-gpu-guide.png")
            page.check("#gpuHide")
            page.click("#gpuDlg form button")
            page.reload()
            page.locator("#statusPill").click()
            expect(page.locator("#gpuGuideBtn")).to_be_visible(timeout=30_000)
            expect(page.locator("#gpuDlg")).to_be_hidden()
            page.click("#gpuGuideBtn")
            page.uncheck("#gpuHide")  # leave the profile as found
            page.click("#gpuDlg form button")
            page.evaluate("() => api.preload()")
            expect(page.locator("#status")).to_contain_text("fast: NER + rules", timeout=MODEL_TIMEOUT_MS)
        page.screenshot(path=SHOTS / "1-welcome.png")

        # 1. upload -> fast results immediately, deep results later
        page.set_input_files("#fileInput", FX / "hop_dong_tin_dung.pdf")
        dlg = page.locator("#reviewDlg")
        expect(dlg).to_be_visible(timeout=10_000)
        expect(page.locator('mark.ent.lb-IdentityNumber[data-src~="rule"]').first).to_be_visible()
        expect(page.locator('mark.ent.lb-Customer[data-src~="ner"]').first).to_be_visible()
        if NO_GPU:  # no LLM: the deep pass says so and the NER result stands (fail honest, never claim "deep")
            expect(page.locator("#deepBar")).to_contain_text("Lớp LLM không khả dụng")
            page.screenshot(path=SHOTS / "2-review-fast.png")
        else:
            expect(page.locator("#deepBar")).to_contain_text("đang phân tích")
            page.screenshot(path=SHOTS / "2-review-fast.png")
            expect(page.locator("#deepBar")).to_contain_text("Đã phân tích ngữ cảnh", timeout=300_000)
            health = page.locator('mark.ent.lb-Health[data-src~="llm"]')
            expect(health).to_have_count(1)
            expect(page.locator("#previewView")).to_contain_text("[Health_1]")
            expect(page.locator("#previewView")).not_to_contain_text("viêm gan B")
            page.screenshot(path=SHOTS / "3-review-deep.png")

        # scroll sync: the same line sits at the top of both panes, in both directions
        top_lines = """() => {
          const o = document.querySelector('#origView'), p = document.querySelector('#previewView');
          const lines = [...p.querySelectorAll('.ln')];
          let oi = 0; while (oi + 1 < review.lineStarts.length && origLineTop(oi + 1) <= o.scrollTop + 1) oi++;
          const pi = lines.findIndex(l => l.offsetTop + l.offsetHeight > p.scrollTop + 1);
          return {oi, pi, o: o.scrollTop, p: p.scrollTop, n: lines.length, ln: review.lineStarts.length};
        }"""
        page.locator("#origView").evaluate("el => el.scrollTop = el.scrollHeight * 0.45")
        page.wait_for_timeout(300)
        r = page.evaluate(top_lines)
        assert r["n"] == r["ln"] and r["p"] > 0 and abs(r["oi"] - r["pi"]) <= 1, r
        page.screenshot(path=SHOTS / "3b-scroll-sync.png")
        page.locator("#origView").evaluate("el => el.scrollTop = el.scrollHeight")
        page.wait_for_timeout(300)
        r = page.evaluate("() => { const p = document.querySelector('#previewView'); return p.scrollHeight - p.clientHeight - p.scrollTop; }")
        assert r <= 2, f"preview not at bottom: {r}px left"
        page.locator("#previewView").evaluate("el => el.scrollTop = 0")
        page.wait_for_timeout(300)
        assert page.locator("#origView").evaluate("el => el.scrollTop") <= 2, "original did not follow the preview"

        # 2. switch a layer off -> what it found would leak, sending is disabled
        layer = "ner" if NO_GPU else "llm"
        page.click(f'#layerFilters button[data-layer="{layer}"]')
        if not NO_GPU:
            expect(page.locator("mark.ent.lb-Health.leak")).to_have_count(1)
            expect(page.locator("#previewView")).to_contain_text("viêm gan B")
        else:
            expect(page.locator("mark.ent.leak").first).to_be_visible()
        expect(page.locator("#confirmReview")).to_be_disabled()
        page.screenshot(path=SHOTS / "4-simulate-no-llm.png")
        page.click(f'#layerFilters button[data-layer="{layer}"]')
        expect(page.locator("#confirmReview")).to_be_enabled()

        # 3. send the masked version + a question; reveal real values locally
        page.click("#confirmReview")
        expect(page.locator("#attachChip")).to_contain_text("đã ẩn")
        # 3a. open the masked document beside the chat: clicking a masked word puts its placeholder in the message, again and again
        box = page.locator("#input")
        page.click("#attachChip .open-doc")
        expect(page.locator("#docView .m").first).to_be_visible()
        expect(page.locator("#docView")).to_contain_text("NGUYỄN VĂN ANH")  # next to the original, on this machine
        page.locator('#docView .m [data-ph="[Customer_1]"]').first.click()
        expect(box).to_have_value("[Customer_1] ")
        page.keyboard.type("có số ")
        page.locator('#docView .o mark[data-ph="[IdentityNumber_1]"]').first.click()
        page.locator('#docView .m [data-ph="[Customer_1]"]').first.focus()
        page.keyboard.press("Enter")
        expect(box).to_have_value("[Customer_1] có số [IdentityNumber_1] [Customer_1] ")
        page.screenshot(path=SHOTS / "5a-doc-panel.png")
        page.click("#docCompare")
        expect(page.locator("#docView .o").first).to_be_hidden()
        page.click("#docCompare")
        page.evaluate("() => { input.value = 'ab'; input.setSelectionRange(1, 1); }")  # in the middle of what is typed
        page.locator('#docView .m [data-ph="[Customer_1]"]').first.click()
        expect(box).to_have_value("a [Customer_1] b")
        page.click("#closeDoc")
        expect(page.locator("#docPanel")).to_be_hidden()
        page.fill("#input", "Tóm tắt hợp đồng, bên vay có rủi ro sức khỏe gì không?")
        page.keyboard.press("Enter")
        ai = page.locator(".msg.ai").last
        expect(ai.locator(".reveal")).to_be_visible(timeout=60_000)
        expect(ai).to_contain_text("[Customer_1]")
        if not NO_GPU:
            expect(ai).to_contain_text("[Health_1]")
            expect(ai).not_to_contain_text("viêm gan B")
        page.screenshot(path=SHOTS / "5-chat-masked.png")
        ai.locator(".reveal").click()
        expect(ai).to_contain_text("NGUYỄN VĂN ANH")
        if not NO_GPU:
            expect(ai).to_contain_text("viêm gan B")
        page.screenshot(path=SHOTS / "6-chat-revealed.png")

        # 3b. the sent document opens again; a placeholder in the answer is clickable too, and reaches the AI as it is
        ai.locator(".reveal").click()
        ai.locator('[data-ph="[Customer_1]"]').first.click()
        page.locator(".msg.user .open-doc").first.click()
        page.locator('#docView .m [data-ph="[Phone_1]"]').first.click()
        expect(box).to_have_value("[Customer_1] [Phone_1] ")
        page.keyboard.press("Enter")
        expect(page.locator(".msg.user").last.locator('.sent-as [data-ph="[Phone_1]"]')).to_have_count(1, timeout=60_000)
        expect(page.locator(".msg.user").last.locator(".sent-as")).to_contain_text("[Customer_1] [Phone_1]")
        expect(page.locator(".msg.ai").last.locator(".reveal")).to_be_visible(timeout=60_000)
        page.set_viewport_size({"width": 420, "height": 800})
        page.wait_for_timeout(400)  # the sidebar slides out
        expect(page.locator("#input")).to_be_in_viewport()  # the message box stays in sight under the document
        page.screenshot(path=SHOTS / "5b-doc-panel-mobile.png")
        page.set_viewport_size({"width": 1440, "height": 900})
        page.click("#closeDoc")

        # 4. payload inspector is clean; a scan nobody can read is blocked
        page.click("#inspectorBtn")
        expect(page.locator("#leakBanner")).to_contain_text("Không có giá trị thật nào")
        expect(page.locator("#payloadView")).not_to_contain_text("001090012345")
        page.screenshot(path=SHOTS / "7-inspector.png")
        page.set_input_files("#fileInput", FX / "scan_khong_doc_duoc.pdf")
        expect(page.locator("#blockedDlg")).to_be_visible(timeout=60_000)
        expect(page.locator("#blockedReason")).to_contain_text("scan")
        page.screenshot(path=SHOTS / "8-blocked.png")
        page.click("#blockedDlg button")

        # 5. the same person is one placeholder everywhere (titles like "bà"/"chị" are not part of the token)
        people = set(re.findall(r"\[Customer_\d+\]", page.locator("#payloadView").inner_text()))
        assert people == {"[Customer_1]", "[Customer_2]", "[Customer_3]"}, people  # borrower, guarantor, officer

        # 5a. no .html in the address bar: links, old bookmarks (also through the service worker), query kept
        if not SERVER:
            old = ctx.new_page()
            site = URL.split("?")[0].rsplit("/", 1)[0]
            for path, want in (("chat.html?assistant=echo", "/chat?assistant=echo"), ("anonymize.html", "/anonymize"), ("index.html", "/")):
                old.goto(f"{site}/{path}")
                assert old.evaluate("() => !!navigator.serviceWorker.controller") and old.url == site + want, old.url
            old.close()

        # 5b. deleting a conversation: asks first, then nothing of it is left in the browser or the gateway
        conv = page.evaluate("() => ({id: current.id, key: current.key, doc: sentDocs.get(current.key)[0].attachment_id})")
        page.once("dialog", lambda d: d.dismiss())
        page.click("#convList .conv:has([aria-current=true]) .del")
        assert page.evaluate("(k) => convs.some((c) => c.key === k)", conv["key"]), "cancel must keep it"
        page.screenshot(path=SHOTS / "9-delete.png")
        page.click("#newChat")  # delete one that is not open
        page.once("dialog", lambda d: d.accept())
        page.hover(f'#convList [data-key="{conv["key"]}"]')
        page.click(f'#convList [data-del="{conv["key"]}"]')
        expect(page.locator(f'#convList [data-key="{conv["key"]}"]')).to_have_count(0)
        left = page.evaluate("() => localStorage.getItem('veilguard.convs')")
        assert conv["key"] not in left and "001090012345" not in left, "left in localStorage"
        gone = page.evaluate("(id) => api.preview({attachment_id: id}).then(() => false, () => true)", conv["doc"])
        assert gone, "the gateway still has the document"
        while page.locator("#convList .conv").count() > 1:
            page.once("dialog", lambda d: d.accept())
            page.click("#convList .conv:has([aria-current=true]) .del")
        page.once("dialog", lambda d: d.accept())
        page.click("#convList .del")  # the last one: an empty conversation takes its place
        expect(page.locator("#convList .conv")).to_have_count(1)
        expect(page.locator(".welcome")).to_be_visible()

        # 6. anonymize page, reached from the landing page: file -> review -> masked text, nothing is sent
        if not SERVER:
            site = URL.split("?")[0].rsplit("/", 1)[0] + "/"
            anon = ctx.new_page()
            anon.on("pageerror", lambda e: errors.append(f"anonymize pageerror: {e}"))
            anon.on("console", lambda m: m.type == "error" and errors.append(f"anonymize console: {m.text}"))
            anon.goto(site)
            expect(anon.locator("h1")).to_contain_text("Gửi tài liệu cho AI")
            expect(anon.locator("#demo")).to_have_class(re.compile("sent"), timeout=10_000)  # the demo plays by itself
            expect(anon.locator(".paper")).not_to_contain_text("079090012345")
            anon.click("text=Ẩn danh tài liệu")
            expect(anon.locator("#status")).to_contain_text("Chạy trên máy bạn", timeout=30_000)
            if NO_GPU:
                anon.click("#gpuDlg form button")
            anon.set_input_files("#fileInput", FX / "hop_dong_tin_dung.pdf")
            expect(anon.locator("#reviewDlg")).to_be_visible(timeout=15_000)
            expect(anon.locator('mark.ent[data-src~="ner"]').first).to_be_visible(timeout=60_000)
            anon.click("#confirmReview")
            expect(anon.locator("#resultView")).to_contain_text("[IdentityNumber_1]")
            expect(anon.locator("#resultView")).not_to_contain_text("001090012345")
            check_exports(anon, ["001090012345", "0912 345 678"], {"pdf", "docx", "txt", "md"})

            # 7. other formats: a progress bar from the first moment, review, export in the same format
            for name, secrets_, formats in (("don_tro_cap.docx", ["031191004455", "Đặng Thùy Linh"], {"docx", "pdf", "txt", "md"}),
                                            ("bang_nhan_su.xlsx", ["001090012346", "0905 111 222"], {"xlsx", "csv", "docx", "pdf", "txt", "md"}),
                                            ("khach_hang.csv", ["0988 221 334"], {"csv", "xlsx", "docx", "pdf", "txt", "md"})):
                anon.evaluate("""() => { window.stages = []; new MutationObserver(() => { const s = document.querySelector('#scanJob .stage');
                    if (s && !document.querySelector('#scanJob').hidden) stages.push(s.textContent); }).observe(document.querySelector('#scanJob'), {subtree: true, childList: true, characterData: true, attributes: true}); }""")
                anon.set_input_files("#fileInput", FX / name)
                expect(anon.locator("#reviewDlg")).to_be_visible(timeout=15_000)
                assert anon.evaluate("() => stages.length") >= 2, f"no progress shown for {name}"
                expect(anon.locator("#scanJob")).to_be_hidden()
                anon.screenshot(path=SHOTS / f"11-review-{name}.png")
                anon.click("#confirmReview")
                expect(anon.locator("#resultInfo")).to_contain_text(name)
                expect(anon.locator("#saveFormat option").first).to_have_attribute("value", name.rsplit(".")[-1])
                check_exports(anon, secrets_, formats)
            # 8. scans and photos are read here (OCR): every picture coding scanners use, then a phone photo
            for name, seen in (("scan_giay_xac_nhan.pdf", ["001192004417", "0912 887 340", "036088001123", "0987 110 254"]), ("anh_chup.jpg", ["001192004417", "0912 887 340"])):
                anon.evaluate("() => { stages.length = 0; }")
                t0 = time.time()
                anon.set_input_files("#fileInput", FX / name)
                expect(anon.locator("#reviewDlg")).to_be_visible(timeout=60_000)
                print(f"  {name}: read and reviewed in {time.time() - t0:.1f} s")
                assert any("OCR" in s for s in anon.evaluate("() => stages")), f"no OCR progress for {name}"
                expect(anon.locator("#warnBox")).to_contain_text("OCR")
                expect(anon.locator("#previewView")).to_contain_text("[IdentityNumber_")
                for v in seen:
                    expect(anon.locator("#origView")).to_contain_text(v)
                    expect(anon.locator("#previewView")).not_to_contain_text(v)
                anon.screenshot(path=SHOTS / f"13-ocr-{name}.png")
                anon.click("#confirmReview")
                check_exports(anon, seen, {"pdf", "docx", "txt", "md"})
            # cancelled while it reads: the OCR workers end with it
            anon.set_input_files("#fileInput", FX / "scan_giay_xac_nhan.pdf")
            expect(anon.locator("#scanJob .stage")).to_contain_text("OCR", timeout=20_000)
            anon.click("#scanJob button")
            expect(anon.locator("#scanJob")).to_be_hidden()
            expect(anon.locator("#blockedDlg")).to_be_hidden()
            anon.wait_for_timeout(4000)  # Chrome lets a busy worker run 2 s before it is killed
            assert not [w for w in anon.workers if "ocr-worker" in w.url], "OCR workers left running"
            # a file that takes time shows how far it is and can be cancelled
            anon.evaluate("""() => { window.realScan = api.scan; api.scan = (f, m, c, signal, step) => { step({layer: 'text', done: 3, total: 10}); return new Promise(() => {}); }; }""")
            anon.set_input_files("#fileInput", FX / "hop_dong_tin_dung.pdf")
            expect(anon.locator("#scanJob .stage")).to_contain_text("3/10")
            anon.screenshot(path=SHOTS / "12-progress.png")
            anon.click("#scanJob button")
            expect(anon.locator("#scanJob")).to_be_hidden()
            expect(anon.locator("#blockedDlg")).to_be_hidden()
            anon.evaluate("() => { api.scan = realScan; }")
            anon.screenshot(path=SHOTS / "10-anonymize.png")
            anon.close()

        # narrow screen sanity (wait for the sidebar slide-out transition)
        page.click("#closeInspector")
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "9-mobile.png")
        ctx.close()

    if not SERVER:
        errors += audit_network(requests, secrets)
        hosts = sorted({urlparse(u).netloc for _, u, _ in requests if not u.startswith(("blob:", "data:"))})
        print(f"network: {len(requests)} requests, 0 allowed with a body; hosts: {', '.join(hosts)}")
    if errors:
        print("\n".join(errors))
        sys.exit(1)
    mode = "server" if SERVER else "browser, no GPU" if NO_GPU else "browser, WebGPU"
    print(f"UI smoke passed ({mode}): 4 demo steps, screenshots in {SHOTS}")


if __name__ == "__main__":
    main()
