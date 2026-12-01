"""How well scans are read, and what that does to detection.

Run: .venv/bin/python backend/scripts/eval_ocr.py [--detect]
Every eval document becomes a picture (clean / office scan / phone photo / turned), is read back and compared: CER = character
error rate, gold = sensitive values read exactly. --detect adds the recall of rules+NER on the OCR text (needs the GPU).
"""
import io
import json
import random
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(BACKEND), str(BACKEND / "distill")]

import numpy as np  # noqa: E402
import pymupdf  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

import evalset  # noqa: E402
from app import ocr  # noqa: E402

FX = BACKEND / "fixtures"
FONTS = ["/usr/share/fonts/truetype/freefont/FreeSerif.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         str(BACKEND.parent / "frontend/assets/fonts/BeVietnamPro-Regular.ttf")]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


def lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def typeset(text: str, font: int, dpi: int = 200) -> Image.Image:
    w, h, m, px = int(8.27 * dpi), int(11.69 * dpi), int(dpi * .9), int(13 / 72 * dpi)
    f = ImageFont.truetype(FONTS[font % 3], px)
    img = Image.new("L", (w, h), 255)
    d, y = ImageDraw.Draw(img), m
    for line in text.split("\n"):
        cur = ""
        for word in line.split(" "):
            if d.textlength(f"{cur} {word}".strip(), font=f) > w - 2 * m:
                d.text((m, y), cur, 0, font=f)
                y += int(px * 1.4)
                cur = word
            else:
                cur = f"{cur} {word}".strip()
        d.text((m, y), cur, 0, font=f)
        y += int(px * 1.4)
    assert y < h, "text longer than a page"
    return img


def degrade(img: Image.Image, how: str, rng: random.Random) -> Image.Image:
    if how == "clean":
        return img
    if how == "turned":
        return img.rotate(rng.choice([90, 180, 270]), expand=True)
    w, h = img.size
    photo = how == "photo"
    img = img.rotate((2 if photo else 1.2) * rng.choice([-1, 1]), fillcolor=255, resample=Image.BICUBIC)
    if photo:
        dx = w * .03
        img = img.transform((w, h), Image.QUAD, (dx, 0, 0, h, w, h - dx, w - dx, dx), Image.BICUBIC)
    a = np.asarray(img, np.float32)
    a = a * .7 + 35 if photo else a * .82 + 22
    if photo:
        yy, xx = np.mgrid[0:h, 0:w]
        a = a * (.55 + .45 * (1 - xx / w)) * (.85 + .15 * yy / h) + 10
    a += np.random.default_rng(1).normal(0, 10 if photo else 8, a.shape)
    img = Image.fromarray(a.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1 if photo else .7))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=60 if photo else 50)
    return Image.open(buf).convert("L")


def cases() -> list[tuple]:
    out = [(k, typeset(t, n), t, g) for n, (k, t, g) in enumerate(evalset.load() + evalset.load(evalset.TEST)) if t.count("\n") < 30]
    for f, gold in {**json.loads((FX / "expected.json").read_text()), **json.loads((FX / "holdout_expected.json").read_text())}.items():
        for i, p in enumerate(pymupdf.open(FX / f)):
            px, t = p.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY), p.get_text()
            out.append((f"{f}:{i}", Image.frombytes("L", (px.width, px.height), px.samples), t, [g for g in gold if g["text"] in t]))
    return out


def main():
    ner = None
    if "--detect" in sys.argv:
        from app import ai_ner, pii
        ner = ai_ner.load(0)
    show = "--show" in sys.argv
    allc = cases()
    for how in ("clean", "scan", "photo", "turned"):
        t0 = time.time()
        with ThreadPoolExecutor(8) as ex:
            got = list(ex.map(lambda c: ocr.read(degrade(c[1], how, random.Random(c[0]))), allc))
        secs = time.time() - t0
        err = n = gold = hit = det = det0 = 0
        for (k, _, truth, gs), (text, _) in zip(allc, got):
            o, t = norm(text), norm(truth)
            err += lev(o, t)
            n += len(t)
            if ner:
                ents0, ents = pii.detect(norm(truth), ner)[0], pii.detect(text, ner)[0]
            for g in gs:
                v = norm(g["text"])
                gold += 1
                hit += v in o
                if show and v not in o:
                    d, near = min((lev(v, o[i:i + len(v)]), o[i:i + len(v)]) for i in range(max(1, len(o) - len(v) + 1)))
                    print("  ", how, k, repr(v), "->", repr(near))
                if ner and g["label"] not in ("Health", "Income"):
                    ok0 = any(norm(e.text) in v or v in norm(e.text) for e in ents0)
                    ok = any(lev(norm(e.text), v) <= max(1, len(v) // 3) or v in norm(e.text) or (len(e.text) > 3 and norm(e.text) in v) for e in ents)
                    det0, det = det0 + ok0, det + ok
                    if show and ok0 and not ok:
                        print("   missed only on OCR:", how, k, g["label"], repr(v))
        print(f"{how:7} CER {err / n:.4f}  gold {hit}/{gold}  conf {min(c for _, c in got)}-{max(c for _, c in got)}  {secs / len(allc):.2f} s/page (8 threads)"
              + (f"  caught {det} (born-digital {det0})" if ner else ""), flush=True)


if __name__ == "__main__":
    main()
