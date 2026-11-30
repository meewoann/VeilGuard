"""Export the Vietnamese NER model to ONNX for the in-browser pipeline (Transformers.js layout), check it against
PyTorch on the fixtures, and split big files into <25 MiB parts (Cloudflare Pages per-file limit).

Only fp16 is published: it gives exactly the PyTorch entities on every fixture. int8 (dynamic, even per-channel)
is half the size but cuts a name short on the hold-out set ("TRẦN QUỐC" -> "TRẦN"), and recall comes first.

Run: .venv/bin/python backend/scripts/export_ner_onnx.py   (writes frontend/models/, gitignored)
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from huggingface_hub import snapshot_download
import onnx
from onnxruntime.transformers.float16 import convert_float_to_float16
from transformers import AutoModelForTokenClassification, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app import ai_ner  # noqa: E402
from scripts.eval_layers import load_fixtures  # noqa: E402

OUT = ROOT / "frontend" / "models" / ai_ner.MODEL
PART = 20 * 2**20  # bytes per part, under the 25 MiB Pages limit


def export(tok, model, path: Path):
    enc = tok("Ông Nguyễn Văn A sống ở Hà Nội.", return_tensors="pt")
    names = ["input_ids", "attention_mask", "token_type_ids"]
    axes = {n: {0: "batch", 1: "seq"} for n in names} | {"logits": {0: "batch", 1: "seq"}}
    torch.onnx.export(model, tuple(enc[n] for n in names), str(path), input_names=names, output_names=["logits"],
                      dynamic_axes=axes, opset_version=17, dynamo=False)


def agreement(tok, model, path: Path, texts: list[str]) -> tuple[float, float]:
    """Share of tokens whose argmax label matches PyTorch, and the max |logit| difference."""
    sess = ort.InferenceSession(str(path))
    same = total = 0
    worst = 0.0
    for text in texts:
        for _, chunk in ai_ner.chunks(tok, text):
            enc = tok(chunk, return_tensors="pt")
            with torch.no_grad():
                ref = model(**enc).logits.numpy()
            got = sess.run(None, {k: v.numpy() for k, v in enc.items()})[0]
            same += int((ref.argmax(-1) == got.argmax(-1)).sum())
            total += ref.shape[1]
            worst = max(worst, float(np.abs(ref - got).max()))
    return same / total, worst


def split(path: Path) -> dict | None:
    """file -> file.part0..N; the browser joins them back (frontend/local/worker.js) using parts.json."""
    data = path.read_bytes()
    if len(data) <= PART:
        return None
    n = 0
    for n, i in enumerate(range(0, len(data), PART)):
        Path(f"{path}.part{n}").write_bytes(data[i:i + PART])
    path.unlink()
    return {"n": n + 1, "size": len(data)}


def main():
    src = Path(snapshot_download(ai_ner.MODEL))
    tok = AutoTokenizer.from_pretrained(src)
    model = AutoModelForTokenClassification.from_pretrained(src).eval()
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "onnx").mkdir(parents=True)
    for f in ("config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.txt"):
        shutil.copy(src / f, OUT / f)

    fp32 = OUT / "onnx" / "model.onnx"
    export(tok, model, fp32)
    fp16 = OUT / "onnx" / "model_fp16.onnx"
    onnx.save(convert_float_to_float16(onnx.load(fp32), keep_io_types=True), fp16)
    fp32.unlink()

    texts = [t for _, t, _ in load_fixtures() + load_fixtures(holdout=True)]
    acc, worst = agreement(tok, model, fp16, texts)
    print(f"{fp16.name} {fp16.stat().st_size / 2**20:.1f} MiB  argmax agreement {acc:.4f}  max|Δlogit| {worst:.3f}")

    parts = {}
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and (n := split(p)):
            parts[str(p.relative_to(OUT.parents[1]))] = n
    listing = OUT.parents[1] / "parts.json"
    old = json.loads(listing.read_text()) if listing.exists() else {}  # keep the LLM's parts (backend/distill/export_onnx.py)
    listing.write_text(json.dumps({k: v for k, v in old.items() if not k.startswith(ai_ner.MODEL)} | parts, indent=1))
    print("split:", parts)


if __name__ == "__main__":
    main()
