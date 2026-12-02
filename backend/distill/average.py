"""Average the weights of two fine-tunings of the same base model (here: 2 epochs on half the data, and 3 epochs on all of it). The
average finds more than either one. Run: .venv/bin/python backend/distill/average.py data/distill/pilot data/distill/student data/distill/soup [weight of a, 0.5]"""
import shutil
import sys
from pathlib import Path

from safetensors.torch import load_file, save_file

a, b, out = map(Path, sys.argv[1:4])
w = float(sys.argv[4]) if len(sys.argv) > 4 else 0.5
out.mkdir(parents=True, exist_ok=True)
for f in b.iterdir():
    if f.name != "model.safetensors": shutil.copyfile(f, out / f.name)
x, y = load_file(a / "model.safetensors"), load_file(b / "model.safetensors")
save_file({k: (w * x[k].float() + (1 - w) * y[k].float()).to(y[k].dtype).contiguous() for k in y}, out / "model.safetensors", metadata={"format": "pt"})
