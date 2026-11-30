"""Model cache + PWA check in a real Chrome (GPU, needs DISPLAY):

  1. first visit (fresh profile): models download; meanwhile a PDF is opened and must get a fast scan at once,
     NER as soon as it is ready, and the reviewed attachment must be re-scanned deep once the LLM lands
  2. close Chrome, reopen: models must load from disk (source = "disk", no model download) in <= 15 s
  3. install the PWA (CDP PWA.install), check persisted storage, open the app window, time the load again

Run: .venv/bin/python backend/scripts/cache_check.py [URL] [--keep-profile] [--pwa-only]
     (URL defaults to `make web-serve`; the profile lives in .tools/cache-check-profile and is wiped first)
Writes logs/perf/cache_check.json.
"""
import json
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FX = ROOT / "backend" / "fixtures"
PROFILE = ROOT / ".tools" / "cache-check-profile"
OUT = ROOT / "logs" / "perf" / "cache_check.json"
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
URL = ARGS[0] if ARGS else "http://127.0.0.1:8080/chat"
GPU_FLAGS = ["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--window-position=-3000,0"]
READY = "deep: NER + Qwen3-0.6B + rules"
LIMIT_S = 15


def launch(p):
    ctx = p.chromium.launch_persistent_context(PROFILE, channel="chrome", headless=False, args=GPU_FLAGS,
                                               viewport={"width": 1440, "height": 900})
    model_downloads = []
    ctx.on("request", lambda r: model_downloads.append(r.url) if ".onnx" in r.url else None)
    return ctx, model_downloads


def cfg(page):
    return page.evaluate("() => api.config()")


def first_visit(p) -> dict:
    ctx, downloads = launch(p)
    page = ctx.new_page()
    page.goto(URL)
    expect(page.locator("#status")).to_contain_text("Chạy trên máy bạn", timeout=30_000)
    c = cfg(page)
    out = {"source_before": c["source"], "storage": c["storage"]}
    t0 = time.time()
    page.evaluate("() => api.preload()")

    # usable while loading: fast scan right away, NER as soon as it is there, deep later
    page.set_input_files("#fileInput", FX / "hop_dong_tin_dung.pdf")
    expect(page.locator("#reviewDlg")).to_be_visible(timeout=15_000)
    out["fast_scan_s"] = round(time.time() - t0, 1)
    expect(page.locator("#scanMode")).to_contain_text("Quét nhanh")
    expect(page.locator('mark.ent[data-src~="ner"]').first).to_be_visible(timeout=120_000)
    out["ner_rescan_s"] = round(time.time() - t0, 1)
    expect(page.locator("#scanMode")).to_contain_text("Quét nhanh")  # still fast: the LLM is downloading
    page.screenshot(path=ROOT / "logs" / "ui" / "cache-1-fast-while-loading.png")
    page.click("#confirmReview")  # send-ready before the LLM: pending attachment marked fast
    expect(page.locator("#attachChip")).to_contain_text("Quét nhanh")
    expect(page.locator("#attachChip")).to_contain_text("Quét sâu", timeout=60 * 60_000)
    expect(page.locator("#attachChip")).to_contain_text("đã quét lại")
    out["pending_deep_rescan_s"] = round(time.time() - t0, 1)
    expect(page.locator("#status")).to_contain_text(READY, timeout=60_000)
    out["first_load_s"] = round(time.time() - t0, 1)
    page.screenshot(path=ROOT / "logs" / "ui" / "cache-2-ready.png")
    c = cfg(page)
    out.update(source_after=c["source"], storage_after=c["storage"], cache_errors=c["cache_errors"],
               model_requests=len(downloads))
    ctx.close()
    return out


def reopen(p, label: str) -> dict:
    ctx, downloads = launch(p)
    page = ctx.new_page()
    t0 = time.time()
    page.goto(URL)
    expect(page.locator("#status")).to_contain_text("Chạy trên máy bạn", timeout=30_000)
    source = cfg(page)["source"]
    expect(page.locator("#status")).to_contain_text(READY, timeout=120_000)
    out = {"load_s": round(time.time() - t0, 1), "source": source, "model_requests_to_network": [
        u for u in downloads if urlparse(u).netloc != urlparse(URL).netloc]}
    c = cfg(page)
    out.update(storage=c["storage"], cache_errors=c["cache_errors"], warmup_s=c["warmup_s"])
    page.screenshot(path=ROOT / "logs" / "ui" / f"cache-3-{label}.png")
    ctx.close()
    return out


def pwa(p) -> dict:
    ctx, _ = launch(p)
    page = ctx.new_page()
    page.goto(URL)
    expect(page.locator("#status")).to_contain_text("Chạy trên máy bạn", timeout=30_000)
    page.evaluate("() => navigator.serviceWorker.ready.then(() => true)")  # installable needs an active service worker
    cdp = ctx.new_cdp_session(page)
    manifest_id = urljoin(URL, "./")  # manifest "id": "./"
    out = {"persisted_before_install": page.evaluate("() => navigator.storage.persisted()")}
    cdp.send("PWA.install", {"manifestId": manifest_id})
    # CDP installs open-in-tab by default; the install button gives a window, so ask for that
    cdp.send("PWA.changeAppUserSettings", {"manifestId": manifest_id, "displayMode": "standalone"})
    time.sleep(2)
    out["os_app_state"] = cdp.send("PWA.getOsAppState", {"manifestId": manifest_id})
    out["persisted_after_install"] = page.evaluate("() => navigator.storage.persist()")
    ctx.close()

    ctx, downloads = launch(p)
    page = ctx.new_page()
    page.goto("about:blank")
    cdp = ctx.new_cdp_session(page)
    t0 = time.time()
    with ctx.expect_page(timeout=30_000) as app_page:
        cdp.send("PWA.launch", {"manifestId": manifest_id})
    app = app_page.value
    expect(app.locator("#status")).to_contain_text(READY, timeout=120_000)
    out["app_load_s"] = round(time.time() - t0, 1)
    out["standalone"] = app.evaluate("() => matchMedia('(display-mode: standalone)').matches")
    out["persisted_in_app"] = app.evaluate("() => navigator.storage.persisted()")
    out["source_in_app"] = cfg(app)["source"]
    out["model_requests_to_network"] = [u for u in downloads if urlparse(u).netloc != urlparse(URL).netloc]
    app.screenshot(path=ROOT / "logs" / "ui" / "cache-4-pwa.png")
    ctx.close()
    return out


def main():
    if "--keep-profile" not in sys.argv:
        shutil.rmtree(PROFILE, ignore_errors=True)
    (ROOT / "logs" / "ui").mkdir(parents=True, exist_ok=True)
    res = {"url": URL}
    with sync_playwright() as p:
        if "--keep-profile" not in sys.argv:
            res["first_visit"] = first_visit(p)
            print("first visit:", json.dumps(res["first_visit"], ensure_ascii=False), flush=True)
        if "--pwa-only" not in sys.argv:
            res["reopen"] = reopen(p, "reopen")
            print("reopen:", json.dumps(res["reopen"], ensure_ascii=False), flush=True)
        res["pwa"] = pwa(p)
        print("pwa:", json.dumps(res["pwa"], ensure_ascii=False), flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    OUT.write_text(json.dumps({**prev, **res}, ensure_ascii=False, indent=1))
    res = {**prev, **res}
    problems = []
    if res["reopen"]["load_s"] > LIMIT_S:
        problems.append(f"reopen took {res['reopen']['load_s']} s > {LIMIT_S} s")
    if res["reopen"]["source"] != {"ner": "disk", "llm": "disk"}:
        problems.append(f"models not read from disk after reopen: {res['reopen']['source']}")
    if res["reopen"]["model_requests_to_network"]:
        problems.append("model files downloaded again after reopen")
    if not res["pwa"].get("standalone"):
        problems.append("the installed app did not open in its own window (display-mode standalone)")
    if res["pwa"].get("app_load_s", 99) > LIMIT_S:
        problems.append(f"PWA load took {res['pwa'].get('app_load_s')} s > {LIMIT_S} s")
    print("\n".join(problems) or f"cache check passed: reopen {res['reopen']['load_s']} s, PWA {res['pwa']['app_load_s']} s")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
