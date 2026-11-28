"""llama.cpp backend for the local LLM layer: the same Qwen3-4B-Instruct-2507, quantised to GGUF Q8_0, run with
CUDA and prompt-lookup decoding. Same prompt, chunking, parsing and anti-hallucination validation as the
transformers backend (inherited from ai_llm._Detector); only how tokens are produced changes.

Optional dependency: `.venv/bin/pip install -r backend/requirements-gguf.txt` (or `make setup-gguf`).
Importing this module raises ImportError when it isn't installed, and ai_llm.load() falls back to hf-fast.
"""
import ctypes
import glob
import sys
import time
from pathlib import Path

from app import ai_llm


def _preload_cuda12():
    """The prebuilt llama.cpp wheel links CUDA 12; torch in this venv ships CUDA 13. Load the pip-installed
    CUDA 12 runtime/cuBLAS (nvidia-*-cu12) globally so the wheel finds them without LD_LIBRARY_PATH."""
    site = next((Path(p) for p in sys.path if p.endswith("site-packages") and Path(p, "nvidia").is_dir()), None)
    if site is None:
        return
    for name in ("libcudart.so.12", "libcublasLt.so.12", "libcublas.so.12"):
        for path in glob.glob(str(site / "nvidia" / "*" / "lib" / name)):
            ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)


_preload_cuda12()
from huggingface_hub import hf_hub_download  # noqa: E402
from llama_cpp import Llama  # noqa: E402  (ImportError here -> caller falls back)
from llama_cpp.llama_speculative import LlamaPromptLookupDecoding  # noqa: E402

N_CTX = 4096  # chunk (<= 2400 chars) + system prompt + output fit easily; also bounds the logits buffer (~2.5 GB RAM)


class GgufLLM(ai_llm._Detector):
    backend = "llama.cpp"

    def __init__(self):
        self.name = f"{ai_llm.GGUF_REPO}/{ai_llm.GGUF_FILE}"
        path = hf_hub_download(ai_llm.GGUF_REPO, ai_llm.GGUF_FILE)  # cached; works with HF_HUB_OFFLINE=1
        draft = LlamaPromptLookupDecoding(num_pred_tokens=ai_llm.PROMPT_LOOKUP) if ai_llm.PROMPT_LOOKUP else None
        # logits_all is required by speculative (prompt-lookup) verification in llama-cpp-python
        self.llm = Llama(model_path=path, n_gpu_layers=-1, n_ctx=N_CTX, flash_attn=True, logits_all=True,
                         draft_model=draft, seed=0, verbose=False)
        self.stats: list[dict] = []

    def generate(self, texts: list[str], max_new_tokens: int | None = None) -> list[str]:
        out = []
        for text in texts:
            t0 = time.perf_counter()
            r = self.llm.create_chat_completion(
                messages=[{"role": "system", "content": ai_llm.system_prompt()}, {"role": "user", "content": text}],
                temperature=0.0, top_k=1, max_tokens=max_new_tokens or ai_llm.MAX_NEW_TOKENS)
            u = r["usage"]
            self.stats.append({"batch": 1, "in_tokens": u["prompt_tokens"], "out_tokens": u["completion_tokens"],
                               "max_out": u["completion_tokens"], "s": round(time.perf_counter() - t0, 3)})
            out.append(r["choices"][0]["message"]["content"] or "")
        return out

    def stream_chat(self, messages: list[dict], max_new_tokens: int = 700):
        try:
            for part in self.llm.create_chat_completion(messages=messages, temperature=0.0, top_k=1,
                                                        max_tokens=max_new_tokens, stream=True):
                piece = part["choices"][0]["delta"].get("content")
                if piece:
                    yield piece
        except ValueError:  # conversation longer than N_CTX
            yield "\n\n_(Hội thoại đã vượt độ dài ngữ cảnh của chế độ local; hãy mở cuộc trò chuyện mới.)_"
