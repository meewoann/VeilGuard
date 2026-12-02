"""The real thing: the eval set and the fixtures through api.scan(deep) in Chrome (WebGPU, 4-bit weights). Needs the site on 8080 and a
desktop session. Run: .venv/bin/python backend/distill/eval_web.py [-v]   -> logs/perf/distill_web.json"""
import base64
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend")); sys.path.insert(0, str(ROOT / "backend/scripts"))
import eval_layers as ev  # noqa: E402
from distill import evalset  # noqa: E402
from ui_smoke import GPU_FLAGS, latest_build  # noqa: E402

SCAN = """async (b64) => { const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const t = performance.now(); const r = await api.scan(new File([bytes], "a.txt"), "deep", null); return {...r, wall: performance.now() - t}; }"""


def main():
    sets = {"eval": evalset.load(), "test": evalset.load(evalset.TEST), "english": evalset.load(evalset.ENGLISH), "fixtures": ev.load_fixtures() + ev.load_fixtures(holdout=True)}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(ROOT / ".tools/chrome-profile", channel="chrome", headless=False, args=GPU_FLAGS)
        page = ctx.new_page(); page.goto("http://127.0.0.1:8080/anonymize?api=local"); latest_build(page)
        page.wait_for_function("() => typeof api !== 'undefined' && api", timeout=60_000)
        t = time.time(); page.evaluate("() => api.preload()")
        page.wait_for_function("() => ['ready', 'unavailable'].includes(api.config().llm) && api.config().ner === 'ready'", timeout=600_000)
        cfg = page.evaluate("() => api.config()"); assert cfg["llm"] == "ready", cfg["errors"]
        print(f"ready in {time.time() - t:.1f}s {cfg['plan']['llm']} {cfg['models']['llm']}")
        out = {"dtype": cfg["plan"]["llm"]["dtype"], "warmup_s": cfg["warmup_s"]}
        for name, docs in sets.items():
            res = {}
            for dname, text, _ in docs:
                r = page.evaluate(SCAN, base64.b64encode(text.encode()).decode()); assert r["mode"] == "deep", r.get("warnings")
                res[text] = r
            class E:
                def __init__(self, d): self.start, self.end, self.label, self.text, self.source = d["start"], d["end"], d["label"], d["text"], "+".join(d["sources"])
            deep = ev.score(docs, lambda x: [E(e) for e in res[x]["entities"]])
            alone = ev.score(docs, lambda x: [E(e) for e in res[x]["entities"] if "llm" in e["sources"]])
            secs = {d[0]: round(res[d[1]]["wall"] / 1000, 2) for d in docs}
            out[name] = {"deep": deep, "llm": alone, "seconds": secs}
            print(f"== {name}: {sum(secs.values()):.1f}s")
            for k, r in (("llm seen", alone), ("deep", deep)):
                print(f"  {k:9} recall {r['recall_all']:.3f}  precision {r['precision']:.3f}  " + " ".join(f"{lb}={x:.2f}" for lb, x in r["by_label"].items()))
            if "-v" in sys.argv:
                for dname, text, gold in docs:
                    ents, spans = [E(e) for e in res[text]["entities"]], ev.gold_spans(text, gold)
                    miss = [(lb, text[s:t]) for lb, s, t in spans if not any(e.start < t and s < e.end for e in ents)]
                    fp = [(e.label, e.text, e.source) for e in ents if not any(e.start < t and s < e.end for _, s, t in spans)]
                    if miss or fp: print(f"   {dname}: MISS {miss}  FP {fp}")
        ctx.close()
    (ROOT / "logs/perf").mkdir(parents=True, exist_ok=True)
    (ROOT / "logs/perf/distill_web.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
