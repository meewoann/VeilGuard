"""Download the on-device models once (skips what's already cached). After this, run the app with HF_HUB_OFFLINE=1."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from huggingface_hub import hf_hub_download, snapshot_download

from app import ai_llm, ai_ner


for repo in (ai_ner.MODEL, ai_llm.MODEL):
    try:
        path = snapshot_download(repo, local_files_only=True)
        state = "cached"
    except Exception:
        print(f"downloading {repo} ...", flush=True)
        path = snapshot_download(repo)
        state = "downloaded"
    # snapshot dirs hold symlinks into blobs/, so resolve them for the real size
    real = sum(f.resolve().stat().st_size for f in Path(path).rglob("*") if f.is_file()) / 2**30
    print(f"{repo:40} {state:10} {real:.2f} GB")

# GGUF Q8 file for the default "fast" profile (llama.cpp backend), ~4 GB.
gguf_repo, gguf_file = ai_llm.PROFILES["fast"]["GGUF_REPO"], ai_llm.PROFILES["fast"]["GGUF_FILE"]
try:
    path, state = hf_hub_download(gguf_repo, gguf_file, local_files_only=True), "cached"
except Exception:
    print(f"downloading {gguf_file} ...", flush=True)
    path, state = hf_hub_download(gguf_repo, gguf_file), "downloaded"
print(f"{gguf_file:40} {state:10} {Path(path).resolve().stat().st_size / 2**30:.2f} GB")
