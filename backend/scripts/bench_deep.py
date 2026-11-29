"""Deep-scan speed + recall benchmark. Warm-up, then N timed repeats per fixture.

Run: .venv/bin/python backend/scripts/bench_deep.py --label baseline [--repeat 5] [--set KEY=VALUE ...]
--set overrides ai_llm module settings for this run (e.g. --set BATCH=8 --set CHUNK_CHARS=600).
Appends one JSON line per run to logs/perf/results.jsonl. Stop `make dev` first (VRAM).
"""
import argparse
import json
import math
import statistics
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

import torch  # noqa: E402

import eval_layers  # noqa: E402
from app import ai_llm, ai_ner, pii  # noqa: E402

MANDATORY = ("IdentityNumber", "BankAccount", "Phone", "Email")
OUT = BACKEND.parent / "logs" / "perf" / "results.jsonl"


def p95(xs):
    xs = sorted(xs)
    return xs[max(0, math.ceil(0.95 * len(xs)) - 1)]


def parse_value(v: str):
    for cast in (int, float):
        try:
            return cast(v)
        except ValueError:
            pass
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--profile", help="apply an ai_llm profile before --set overrides")
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--holdout", action="store_true", help="also score the hold-out set (one run per doc)")
    args = ap.parse_args()
    if args.profile:
        ai_llm.apply_profile(args.profile)
    overrides = {k: parse_value(v) for k, v in (s.split("=", 1) for s in args.set)}
    for k, v in overrides.items():
        if not hasattr(ai_llm, k):
            sys.exit(f"unknown ai_llm setting: {k}")
        setattr(ai_llm, k, v)

    fixtures = eval_layers.load_fixtures()
    ner = ai_ner.load(0)
    llm = ai_llm.load()
    for _, text, _ in fixtures[:1]:
        pii.detect(text, ner, llm)  # warm-up (CUDA kernels, caches)
    torch.cuda.reset_peak_memory_stats()

    per_file, last_ents = {}, {}
    for name, text, _ in fixtures:
        times, toks_in, toks_out, max_out = [], [], [], []
        for _ in range(args.repeat):
            torch.cuda.synchronize()
            t0 = time.perf_counter()
            ents, info = pii.detect(text, ner, llm)
            torch.cuda.synchronize()
            times.append(time.perf_counter() - t0)
            assert info["mode"] == "deep", info
            toks_in.append(sum(s["in_tokens"] for s in llm.stats))
            toks_out.append(sum(s["out_tokens"] for s in llm.stats))
            max_out.append(max((s["max_out"] for s in llm.stats), default=0))
        last_ents[text] = ents
        per_file[name] = {"chars": len(text), "mean_s": round(statistics.mean(times), 2), "p95_s": round(p95(times), 2),
                          "in_tokens": toks_in[-1], "out_tokens": toks_out[-1], "max_out": max_out[-1],
                          "calls": len(llm.stats)}

    r = eval_layers.score(fixtures, last_ents.__getitem__)
    h = None
    if args.holdout:
        hold = eval_layers.load_fixtures(holdout=True)
        h = eval_layers.score(hold, lambda t: pii.detect(t, ner, llm)[0])
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=BACKEND).stdout.strip()
    row = {
        "label": args.label, "commit": commit, "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "repeat": args.repeat,
        "profile": ai_llm.PROFILE, "backend": llm.backend, "model": llm.name,
        "settings": {k: getattr(ai_llm, k) for k in ("OUTPUT_FORMAT", "CHUNK_CHARS", "BATCH", "PROMPT_LOOKUP")} | overrides,
        "vram_peak_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        "gpu_used_gb": round((lambda f, t: (t - f) / 2**30)(*torch.cuda.mem_get_info()), 2),  # whole GPU incl. llama.cpp
        "files": per_file, "recall_all": round(r["recall_all"], 4), "recall_no_ctx": round(r["recall"], 4),
        "precision": round(r["precision"], 4), "by_label": {k: round(v, 3) for k, v in r["by_label"].items()},
    }
    if h:
        row["holdout"] = {"recall_all": round(h["recall_all"], 4), "precision": round(h["precision"], 4),
                          "by_label": {k: round(v, 3) for k, v in h["by_label"].items()}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"== {args.label} @ {commit}  profile={ai_llm.PROFILE} backend={llm.backend} model={llm.name}\n"
          f"   settings={row['settings']}  GPU used {row['gpu_used_gb']} GB (torch peak {row['vram_peak_gb']} GB)")
    for name, d in per_file.items():
        print(f"  {name:28} {d['chars']:5} ch  mean {d['mean_s']:6.2f}s  p95 {d['p95_s']:6.2f}s  "
              f"calls {d['calls']}  tok in/out {d['in_tokens']}/{d['out_tokens']} (max_out {d['max_out']})")
    bad = [k for k in MANDATORY if r["by_label"].get(k) != 1.0]
    print(f"  recall_all {r['recall_all']:.4f}  recall* {r['recall']:.4f}  precision {r['precision']:.4f}  "
          f"mandatory {'OK' if not bad else 'FAIL ' + str(bad)}")
    print("  by_label " + " ".join(f"{k}={v:.2f}" for k, v in r["by_label"].items()))
    if h:
        bad_h = [k for k in MANDATORY if h["by_label"].get(k, 1.0) != 1.0]
        print(f"  HOLDOUT recall_all {h['recall_all']:.4f}  precision {h['precision']:.4f}  "
              f"mandatory {'OK' if not bad_h else 'FAIL ' + str(bad_h)}  "
              + " ".join(f"{k}={v:.2f}" for k, v in h["by_label"].items()))


if __name__ == "__main__":
    main()
