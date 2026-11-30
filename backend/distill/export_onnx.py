"""Fine-tuned model -> ONNX for the browser (Transformers.js layout), split into <25 MiB parts for Cloudflare Pages.

q4    4-bit weights, float32 everything else: every WebGPU device
q4f16 4-bit weights, float16 everything else: devices with shader-f16 (smaller, faster)
The embedding and the LM head share one 4-bit matrix (Qwen3-0.6B ties them): 394 MB instead of 920 MB.

Run: .venv/bin/python backend/distill/export_onnx.py data/distill/student [--algo rtn]   -> frontend/models/ (gitignored)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import onnx
from onnx import numpy_helper

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
NAME = "VeilGuard/Qwen3-0.6B-PII-v1"  # a new training run gets a new name: browsers cache by URL
MODELS = ROOT / "frontend" / "models"
OUT = MODELS / NAME
PART = 20 * 2**20


MAX_POSITIONS = 4096  # a chunk (2,400 chars) + prompt + answer; the 40,960 default adds 20 MB of rotary tables


def build(src: Path, dtype: str, algo: str):
    with tempfile.TemporaryDirectory(dir=ROOT / "data") as tmp, tempfile.TemporaryDirectory(dir=ROOT / "data") as small:
        for f in src.iterdir():
            if f.is_file(): Path(small, f.name).symlink_to(f.resolve())
        Path(small, "config.json").unlink()
        Path(small, "config.json").write_text(json.dumps({**json.loads((src / "config.json").read_text()), "max_position_embeddings": MAX_POSITIONS}))
        opts = [f"int4_algo_config={algo}", "shared_embeddings=true", "int4_block_size=32", "int4_accuracy_level=4"] + (["use_webgpu_fp32=true"] if dtype == "q4" else [])
        subprocess.run([sys.executable, "-m", "onnxruntime_genai.models.builder", "-i", small, "-o", tmp, "-p", "int4", "-e", "webgpu", "--extra_options", *opts],
                       check=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": ""}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        m = onnx.load(Path(tmp, "model.onnx"))
        add_zero_points(m)
        data = f"model_{dtype}.onnx_data"
        onnx.save_model(m, OUT / "onnx" / f"model_{dtype}.onnx", save_as_external_data=True, all_tensors_to_one_file=True, location=data, size_threshold=1024)
        print(dtype, (OUT / "onnx" / data).stat().st_size // 2**20, "MiB", flush=True)


def add_zero_points(m):
    """The shared 4-bit matrix is symmetric around 8. MatMulNBits assumes that when no zero points are given, GatherBlockQuantized
    assumes 0, and the builder (0.11.4) refers to zero points it never writes: add them."""
    have = {i.name for i in m.graph.initializer}
    for n in m.graph.node:
        if n.op_type == "GatherBlockQuantized" and n.input[3] not in have:
            rows, blocks = next(i for i in m.graph.initializer if i.name == n.input[2]).dims
            m.graph.initializer.append(numpy_helper.from_array(np.full((rows, (blocks + 1) // 2), 0x88, np.uint8), n.input[3]))


def split():
    parts = json.loads((MODELS / "parts.json").read_text()) if (MODELS / "parts.json").exists() else {}
    parts = {k: v for k, v in parts.items() if not k.startswith("VeilGuard/")}
    for p in sorted(OUT.rglob("*")):
        if not p.is_file() or p.stat().st_size <= PART: continue
        size, n = p.stat().st_size, 0
        with open(p, "rb") as f:
            while chunk := f.read(PART):
                Path(f"{p}.part{n}").write_bytes(chunk); n += 1
        p.unlink()
        parts[str(p.relative_to(MODELS))] = {"n": n, "size": size}
    (MODELS / "parts.json").write_text(json.dumps(parts, indent=1))
    print(parts)


def main():
    src = Path(sys.argv[1])
    algo = sys.argv[sys.argv.index("--algo") + 1] if "--algo" in sys.argv else "k_quant"
    (OUT / "onnx").mkdir(parents=True, exist_ok=True)
    for old in (OUT / "onnx").iterdir(): old.unlink()
    for f in ("tokenizer.json", "tokenizer_config.json", "generation_config.json", "chat_template.jinja"):
        if (src / f).exists(): shutil.copyfile(src / f, OUT / f)
    cfg = json.loads((src / "config.json").read_text())
    cfg["transformers.js_config"] = {"use_external_data_format": {"model_q4.onnx": 1, "model_q4f16.onnx": 1}, "kv_cache_dtype": {"q4f16": "float16", "fp16": "float16"}}
    (OUT / "config.json").write_text(json.dumps(cfg, indent=1))
    for dtype in ("q4", "q4f16"): build(src, dtype, algo)
    split()


if __name__ == "__main__":
    main()
