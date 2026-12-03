"""An independent check: names and diseases in PhoNER_COVID19 (VinAI, NAACL 2021: Vietnamese COVID-19 news, labelled by people other than us).

The data is for research and education only and may not be redistributed: it is downloaded to data/phoner/ (not in git) and only scores
are reported, with the citation. Truong, Dao, Nguyen. "COVID-19 Named Entity Recognition for Vietnamese", NAACL 2021.
  curl -L -o data/phoner/test_syllable.json https://raw.githubusercontent.com/VinAIResearch/PhoNER_COVID19/main/data/syllable/test_syllable.json
Run: .venv/bin/python backend/scripts/eval_phoner.py web               the browser build in Chrome (make web-serve, desktop session)
     .venv/bin/python backend/scripts/eval_phoner.py data/distill/soup  a fine-tuned model in Python (GPU), whole deep pipeline
     add --dev to score the dev split (for choosing between models; the test split is scored once at the end)
Scores: NAME -> Customer and SYMPTOM_AND_DISEASE -> Health recall (masked by any label = not leaked), and how often a LOCATION,
ORGANIZATION or DATE span is masked as a person or a disease (over-masking).
"""
import base64
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend/scripts")]
SPLIT = "dev" if "--dev" in sys.argv else "test"  # pick models on dev, report test once
DATA = ROOT / f"data/phoner/{SPLIT}_syllable.json"
GOLD = {"NAME": "Customer", "SYMPTOM_AND_DISEASE": "Health"}
OTHER = ("LOCATION", "ORGANIZATION", "DATE")
PER_DOC = 20  # sentences put together into one document
NO_SPACE_BEFORE, NO_SPACE_AFTER = {",", ".", ")", ":", ";", "!", "?", "%"}, {"("}


def documents():
    """[(text, [(type, start, end)])]: sentences joined like normal text, the labelled spans at their character offsets."""
    rows = [json.loads(line) for line in open(DATA, encoding="utf-8")]
    docs = []
    for i in range(0, len(rows), PER_DOC):
        text, spans = "", []
        for row in rows[i:i + PER_DOC]:
            starts, prev = [], None
            words = [unicodedata.normalize("NFC", w) for w in row["words"]]  # like docs.py/docs.js: else browser offsets drift
            for w in words:
                if text and not text.endswith("\n") and w not in NO_SPACE_BEFORE and prev not in NO_SPACE_AFTER:
                    text += " "
                starts.append(len(text))
                text += w
                prev = w
            cur = None
            for k, tag in enumerate(row["tags"] + ["O"]):
                if cur and not tag.startswith("I-"):
                    spans.append((cur[0], cur[1], starts[k - 1] + len(words[k - 1])))
                    cur = None
                if tag.startswith("B-"):
                    cur = (tag[2:], starts[k])
            text += "\n"
        docs.append((text, spans))
    return docs


def score(docs, found):
    hit = {t: [0, 0] for t in GOLD}
    over = {t: [0, 0] for t in OTHER}
    missed = []
    for (text, spans), ents in zip(docs, found):
        for t, s, e in spans:
            covered = [x for x in ents if x["start"] < e and s < x["end"]]
            if t in GOLD:
                hit[t][1] += 1
                hit[t][0] += bool(covered)
                if not covered and len(missed) < 30:
                    missed.append((t, text[s:e]))
            elif t in OTHER:
                over[t][1] += 1
                over[t][0] += any(x["label"] in ("Customer", "Health") for x in covered)
    for t, (h, n) in hit.items():
        print(f"  {t:20} recall {h / n:.3f}  ({h}/{n})")
    for t, (h, n) in over.items():
        print(f"  {t:20} masked as a person or disease {h / n:.3f}  ({h}/{n})")
    if "-v" in sys.argv:
        print("  missed:", missed)
    return {t: h / n for t, (h, n) in hit.items()} | {f"over_{t}": h / n for t, (h, n) in over.items()}


def in_chrome(docs):
    from playwright.sync_api import sync_playwright
    from ui_smoke import GPU_FLAGS, latest_build
    out = []
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(ROOT / ".tools/chrome-profile", channel="chrome", headless=False, args=GPU_FLAGS)
        page = ctx.new_page()
        page.goto("http://127.0.0.1:8080/anonymize")
        latest_build(page)
        page.wait_for_function("() => typeof api !== 'undefined' && api", timeout=60_000)
        page.evaluate("() => api.preload()")
        page.wait_for_function("() => api.config().llm === 'ready' && api.config().ner === 'ready'", timeout=600_000)
        print("model:", page.evaluate("() => api.config().models.llm"))
        for text, _ in docs:
            r = page.evaluate("""async (b64) => { const b = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
              return api.scan(new File([b], "a.txt"), "deep", null); }""", base64.b64encode(text.encode()).decode())
            assert r["mode"] == "deep", r.get("warnings")
            out.append(r["entities"])
            if len(out) % 25 == 0: print(f"  {len(out)}/{len(docs)}", flush=True)
    return out


def in_python(docs, path):
    from app import ai_ner, pii
    from distill.evaluate import Student
    llm, ner = Student(path), ai_ner.load(-1)
    out = []
    for k, (text, _) in enumerate(docs, 1):
        out.append([{"start": e.start, "end": e.end, "label": e.label} for e in pii.detect(text, ner, llm)[0]])
        if k % 25 == 0: print(f"  {k}/{len(docs)}", flush=True)
    return out


def main():
    which = [a for a in sys.argv[1:] if not a.startswith("-")][0]
    docs = documents()
    print(f"PhoNER_COVID19 {SPLIT}: {len(docs)} documents of {PER_DOC} sentences, {sum(len(t) for t, _ in docs)} characters")
    found = in_chrome(docs) if which == "web" else in_python(docs, which)
    res = score(docs, found)
    out = ROOT / "logs/perf"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"phoner_{SPLIT}_{Path(which).name}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
