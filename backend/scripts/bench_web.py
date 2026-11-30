"""Old pipeline (Python server) vs new pipeline (in the browser): recall, precision, deep-scan latency, RAM, VRAM
on the tuning + hold-out fixtures. Both go through their real entry point (POST /api/scan vs api.scan in the page).

One side at a time (both 4B models don't fit a 12 GB GPU together); results are merged into one file:
  --side server    needs `make dev` on 8000
  --side browser   needs `make web-serve` on 8080 and nothing else on the GPU; same Chrome profile as ui_smoke.py
                   (models cached). Needs a desktop session (DISPLAY). Add --no-gpu for Chrome without a GPU.
Run: .venv/bin/python backend/scripts/bench_web.py --side server|browser [--no-gpu]
Writes logs/perf/web_vs_server.json and prints both sides.
"""
import base64
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
from eval_layers import CONTEXT_LABELS, gold_spans  # noqa: E402
from ui_smoke import GPU_FLAGS  # noqa: E402

FX = ROOT / "backend" / "fixtures"
WEB, SERVER = "http://127.0.0.1:8080/chat", "http://127.0.0.1:8000"
NO_GPU = "--no-gpu" in sys.argv
SIDE = sys.argv[sys.argv.index("--side") + 1] if "--side" in sys.argv else "browser"
OUT = ROOT / "logs" / "perf" / "web_vs_server.json"


def fixtures():
    sets = []
    for name in ("expected.json", "holdout_expected.json"):
        sets += list(json.loads((FX / name).read_text()).items())
    return sets


def score(results) -> dict:
    """results: [(text, gold, entities)] -> same metrics as eval_layers.score."""
    hit, total = defaultdict(int), defaultdict(int)
    tp = n_det = 0
    for text, gold, ents in results:
        spans = gold_spans(text, gold)
        n_det += len(ents)
        tp += sum(any(e["start"] < t and s < e["end"] for _, s, t in spans) for e in ents)
        for label, s, t in spans:
            total[label] += 1
            hit[label] += any(e["start"] < t and s < e["end"] for e in ents)
    scope = [lb for lb in total if lb not in CONTEXT_LABELS]
    return {"recall_all": round(sum(hit.values()) / sum(total.values()), 4),
            "recall_no_context": round(sum(hit[lb] for lb in scope) / sum(total[lb] for lb in scope), 4),
            "precision": round(tp / n_det, 4) if n_det else 1.0,
            "by_label": {lb: round(hit[lb] / total[lb], 3) for lb in sorted(total)}}


def tree(pids: set[int]) -> set[int]:
    """pids plus all their descendants."""
    children = defaultdict(set)
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                ppid = int((d / "stat").read_text().rsplit(")", 1)[1].split()[1])
                children[ppid].add(int(d.name))
            except (OSError, IndexError, ValueError):
                pass
    out, todo = set(), list(pids)
    while todo:
        p = todo.pop()
        if p not in out:
            out.add(p)
            todo += children[p]
    return out


def rss_gb(pids: set[int]) -> float:
    total = 0
    for p in pids:
        try:
            total += int(next(l for l in Path(f"/proc/{p}/status").read_text().splitlines() if l.startswith("VmRSS")).split()[1])
        except (OSError, StopIteration):
            pass
    return round(total / 2**20, 2)


def vram_gb(pids: set[int]) -> float:
    out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True).stdout
    used = sum(int(m) for p, m in (l.split(", ") for l in out.strip().splitlines() if l) if int(p) in pids)
    return round(used / 1024, 2)


def chrome_pids(profile: Path) -> set[int]:
    roots = set()
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                if str(profile) in (d / "cmdline").read_bytes().decode(errors="ignore"):
                    roots.add(int(d.name))
            except OSError:
                pass
    return tree(roots)


def bench_browser(sets) -> dict:
    profile = ROOT / ".tools" / ("chrome-profile-cpu" if NO_GPU else "chrome-profile")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(profile, channel="chrome", headless=NO_GPU,
                                                   args=["--disable-gpu"] if NO_GPU else GPU_FLAGS)
        page = ctx.new_page()
        page.goto(WEB)
        expect(page.locator("#status")).to_contain_text("Chạy trên máy bạn", timeout=30_000)
        idle = {"rss_gb": rss_gb(chrome_pids(profile)), "vram_gb": vram_gb(chrome_pids(profile))}
        t = time.time()
        page.evaluate("() => api.preload()")
        expect(page.locator("#status")).to_contain_text("fast: NER + rules" if NO_GPU else "deep: NER + Qwen3-0.6B + rules",
                                                       timeout=60 * 60_000)
        load_s = round(time.time() - t, 1)
        cfg = page.evaluate("() => api.config()")
        rows, times = [], {}
        for name, gold in sets:
            b64 = base64.b64encode((FX / name).read_bytes()).decode()
            for run in ("cold", "warm"):
                r = page.evaluate("""async ([name, b64]) => {
                    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
                    const t = performance.now();
                    const r = await api.scan(new File([bytes], name, {type: 'application/pdf'}), 'deep', null);
                    return {...r, wall_ms: Math.round(performance.now() - t)};
                }""", [name, b64])
                times.setdefault(name, {})[run] = r["took_ms"]
            rows.append(("\n\n".join(r["pages"]), gold, r["entities"]))
            times[name]["mode"] = r["mode"]
        loaded = {"rss_gb": rss_gb(chrome_pids(profile)), "vram_gb": vram_gb(chrome_pids(profile))}
        ctx.close()
    return {"pipeline": "browser (Transformers.js, " + ("WASM, no LLM" if NO_GPU else f"WebGPU, LLM {cfg['plan']['llm']['dtype']}") + ")",
            "hardware": cfg["hardware"], "plan": cfg["plan"], "model_load_s": load_s, "warmup_s": cfg["warmup_s"],
            "memory_idle": idle, "memory_loaded": loaded, "deep_ms": times, **score(rows)}


def bench_server(sets) -> dict | None:
    try:
        cfg = httpx.get(f"{SERVER}/api/config", timeout=3).json()
    except httpx.HTTPError:
        return None
    pid = int(subprocess.run(["bash", "-c", "ss -ltnp | grep ':8000 ' | grep -oP 'pid=\\K\\d+' | head -1"],
                             capture_output=True, text=True).stdout.strip())
    rows, times = [], {}
    for name, gold in sets:
        for run in ("cold", "warm"):
            r = httpx.post(f"{SERVER}/api/scan?mode=deep", files={"file": (name, (FX / name).read_bytes())}, timeout=600).json()
            times.setdefault(name, {})[run] = r["took_ms"]
        times[name]["mode"] = r["mode"]
        rows.append(("\n\n".join(r["pages"]), gold, r["entities"]))
    pids = tree({pid})
    return {"pipeline": f"server (Python, {cfg['llm_backend']}, profile {cfg['llm_profile']})", "gpu": cfg["gpu_name"],
            "memory_loaded": {"rss_gb": rss_gb(pids), "vram_gb": vram_gb(pids)}, "deep_ms": times, **score(rows)}


def main():
    sys.path.insert(0, str(FX))
    import make_fixtures  # fixtures are generated, not committed
    make_fixtures.build()
    sets = fixtures()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    key = "server" if SIDE == "server" else "browser_cpu" if NO_GPU else "browser"
    res[key] = bench_server(sets) if SIDE == "server" else bench_browser(sets)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for side, r in res.items():
        if not r:
            print(f"{side}: not running")
            continue
        print(f"\n== {r['pipeline']}")
        print(f"  recall {r['recall_all']:.3f} (without Health/Income {r['recall_no_context']:.3f})  precision {r['precision']:.3f}")
        print(f"  by label: {r['by_label']}")
        print(f"  memory with models loaded: RAM {r['memory_loaded']['rss_gb']} GB, VRAM {r['memory_loaded']['vram_gb']} GB")
        if "model_load_s" in r:
            print(f"  model load {r['model_load_s']} s (warm-up {r['warmup_s']}), idle RAM {r['memory_idle']['rss_gb']} GB")
        for name, t in r["deep_ms"].items():
            print(f"  {name:28} deep warm {t['warm'] / 1000:6.2f} s  cold {t['cold'] / 1000:6.2f} s  mode={t['mode']}")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
