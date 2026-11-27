"""Download the on-device models once (skips what's already cached). After this, run the app with HF_HUB_OFFLINE=1."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from huggingface_hub import snapshot_download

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
