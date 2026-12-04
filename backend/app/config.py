"""All runtime settings come from environment variables (see .env.example). No secrets live in code."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _list(name: str) -> list[str]:
    return [x.strip() for x in os.environ.get(name, "").split(",") if x.strip()]


# "off" skips loading AI models (API-only tests, machines without GPU).
LOAD_MODELS = os.environ.get("VEILGUARD_MODELS", "on") != "off"
MAX_UPLOAD_BYTES = int(os.environ.get("VEILGUARD_MAX_UPLOAD_MB", "20")) * 1024 * 1024
# Frontend is served by the backend from this folder; set to "" to run API-only (FE hosted elsewhere).
FRONTEND_DIR = os.environ.get("VEILGUARD_FRONTEND_DIR", str(ROOT / "frontend"))
# Only needed when the frontend is hosted on a different origin than the API.
CORS_ORIGINS = _list("VEILGUARD_CORS_ORIGINS")
# "0": the chat needs no account (like REQUIRE_LOGIN of the Cloudflare proxy); by default it does, anyone can sign up
REQUIRE_LOGIN = os.environ.get("VEILGUARD_REQUIRE_LOGIN", "1") != "0"
# Deep scan (local LLM) budget per file; on timeout the fast result is returned with a warning.
DEEP_TIMEOUT_S = float(os.environ.get("VEILGUARD_DEEP_TIMEOUT_S", "120"))
# Simulated cloud AI: "echo" (deterministic, quotes what it received) or "local" (the on-device Qwen answers
# the masked conversation). Nothing is ever sent to a real AI service.
ASSISTANT = os.environ.get("VEILGUARD_ASSISTANT", "echo")
# One JSON line per scan/chat: labels, counts, sources, timings. Never document text or values.
AUDIT_LOG = Path(os.environ.get("VEILGUARD_AUDIT_LOG", str(ROOT / "logs" / "audit.jsonl")))
# Local LLM speed profile: fast (llama.cpp GGUF Q8 + prompt lookup) | hf-fast (transformers + prompt lookup)
# | baseline (the pre-optimisation setup). See PERF_REPORT.md.
LLM_PROFILE = os.environ.get("VEILGUARD_LLM_PROFILE", "fast")
# torch.compile the transformers model (-12%, but ~4.5 min first compile). Ignored by the llama.cpp backend.
LLM_COMPILE = os.environ.get("VEILGUARD_LLM_COMPILE", "0") == "1"
