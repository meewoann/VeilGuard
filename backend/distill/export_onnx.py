"""Fine-tuned model -> ONNX for the browser (Transformers.js layout), split into <25 MiB parts for Cloudflare Pages.

q4    4-bit weights, float32 everything else: every WebGPU device
q4f16 4-bit weights, float16 everything else: devices with shader-f16 (smaller, faster)
The embedding and the LM head share one 4-bit matrix (Qwen3-0.6B ties them): 394 MB instead of 920 MB.

Run: .venv/bin/python backend/distill/export_onnx.py data/distill/student [--level 0]   -> frontend/models/ (gitignored)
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
from distill.quant import quantize  # noqa: E402

NAME = "VeilGuard/Qwen3-0.6B-PII-v1"  # a new training run gets a new name: browsers cache by URL
MODELS = ROOT / "frontend" / "models"
OUT = MODELS / NAME
PART = 20 * 2**20


MAX_POSITIONS = 4096  # a chunk (2,400 chars) + prompt + answer; the 40,960 default adds 20 MB of rotary tables


def build(src: Path, dtype: str, level: int):
    with tempfile.TemporaryDirectory(dir=ROOT / "data") as tmp, tempfile.TemporaryDirectory(dir=ROOT / "data") as small:
        for f in src.iterdir():
            if f.is_file(): Path(small, f.name).symlink_to(f.resolve())
        Path(small, "config.json").unlink()
        cfg = json.loads((src / "config.json").read_text())
        Path(small, "config.json").write_text(json.dumps({**cfg, "max_position_embeddings": MAX_POSITIONS}))
        opts = ["int4_algo_config=rtn", "shared_embeddings=true", "int4_block_size=32", f"int4_accuracy_level={level}"] + (["use_webgpu_fp32=true"] if dtype == "q4" else [])
        subprocess.run([sys.executable, "-m", "onnxruntime_genai.models.builder", "-i", small, "-o", tmp, "-p", "int4", "-e", "webgpu", "--extra_options", *opts],
                       check=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": ""}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        m = onnx.load(Path(tmp, "model.onnx"))
        add_zero_points(m)
        own_weights(m, src)
        rotary(m, json.loads((src / "config.json").read_text()))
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


def own_weights(m, src: Path):
    """Replace the builder's 4-bit weights by ours (quant.py): its RTN loses a third of the Health items, ours loses nothing."""
    import torch
    from safetensors import safe_open
    st = safe_open(src / "model.safetensors", "pt")
    init = {i.name: i for i in m.graph.initializer}
    n = 0
    for name in [k for k in init if k.endswith(".MatMul.weight_Q4G32")]:
        key = name.removesuffix(".MatMul.weight_Q4G32")
        key = "model.embed_tokens.weight" if key == "lm_head" else key.replace(".attn.", ".self_attn.") + ".weight"
        codes, scale = zip(*(quantize(c) for c in st.get_tensor(key).float().split(16384)))
        codes, scale = torch.cat(codes).numpy(), torch.cat(scale).numpy()
        packed = codes[..., 0::2] | (codes[..., 1::2] << 4)
        sc = init[name.removesuffix("_Q4G32") + "_scale"]
        assert list(init[name].dims) == list(packed.shape) and list(sc.dims) == list(scale.shape), name
        old = numpy_helper.to_array(sc)
        init[name].CopyFrom(numpy_helper.from_array(packed, name)); sc.CopyFrom(numpy_helper.from_array(scale.astype(old.dtype), sc.name))
        n += 1
    print(n, "matrices quantized", flush=True)


def rotary(m, cfg):
    """transformers 5 keeps rope_theta elsewhere, so the builder silently fell back to 10,000 (Qwen3 uses 1,000,000)."""
    theta = cfg.get("rope_theta") or cfg["rope_parameters"]["rope_theta"]
    init = {i.name: i for i in m.graph.initializer}
    for name, fn in (("cos_cache", np.cos), ("sin_cache", np.sin)):
        old = numpy_helper.to_array(init[name])
        n, half = old.shape
        angle = np.arange(n)[:, None] / theta ** (np.arange(half) / half)
        init[name].CopyFrom(numpy_helper.from_array(fn(angle).astype(old.dtype), name))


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
    level = int(sys.argv[sys.argv.index("--level") + 1]) if "--level" in sys.argv else 4  # 4: int8 activations, 0: float
    (OUT / "onnx").mkdir(parents=True, exist_ok=True)
    for old in (OUT / "onnx").iterdir(): old.unlink()
    for f in ("tokenizer.json", "generation_config.json"): shutil.copyfile(src / f, OUT / f)
    tcfg = json.loads((src / "tokenizer_config.json").read_text())
    if (src / "chat_template.jinja").exists(): tcfg["chat_template"] = (src / "chat_template.jinja").read_text()  # Transformers.js reads it here
    (OUT / "tokenizer_config.json").write_text(json.dumps(tcfg, ensure_ascii=False))
    cfg = json.loads((src / "config.json").read_text())
    cfg["rope_theta"] = cfg.get("rope_theta") or cfg["rope_parameters"]["rope_theta"]
    cfg["transformers.js_config"] = {"use_external_data_format": {"model_q4.onnx": 1, "model_q4f16.onnx": 1}, "kv_cache_dtype": {"q4f16": "float16", "fp16": "float16"}}
    (OUT / "config.json").write_text(json.dumps(cfg, indent=1))
    for dtype in ("q4", "q4f16"): build(src, dtype, level)
    split()


if __name__ == "__main__":
    main()
