import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND / "fixtures"))
sys.path.insert(0, str(BACKEND / "scripts"))
import make_fixtures  # noqa: E402

make_fixtures.build()  # fixtures are generated, not committed


# ---- GPU fixtures: each model is loaded once per test session and shared by every gpu test.

def _need_cuda():
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")


@pytest.fixture(scope="session")
def ner_model():
    _need_cuda()
    from app import ai_ner
    return ai_ner.load(0)


@pytest.fixture(scope="session")
def llm_model():
    _need_cuda()
    from app import ai_llm
    return ai_llm.load()  # the active profile (VEILGUARD_LLM_PROFILE), so tests cover what ships


@pytest.fixture(scope="session")
def docs():
    """[(name, text, gold)] for every fixture."""
    import eval_layers
    return eval_layers.load_fixtures()


@pytest.fixture(scope="session")
def deep_results(docs, ner_model, llm_model):
    """{name: (text, entities, info)} from one deep scan per fixture (~22 s total), reused across tests."""
    from app import pii
    return {name: (text, *pii.detect(text, ner_model, llm_model)) for name, text, _ in docs}


@pytest.fixture(autouse=True)
def audit_log(tmp_path, monkeypatch):
    """Every test writes its audit log to a temp file (never the real logs/), and can read it back."""
    from app import config
    path = tmp_path / "audit.jsonl"
    monkeypatch.setattr(config, "AUDIT_LOG", path)
    from app import assistant
    monkeypatch.setattr(assistant, "ECHO_DELAY", 0)  # no artificial streaming delay in tests
    return path


def parse_ndjson(text: str) -> list[dict]:
    import json
    return [json.loads(line) for line in text.splitlines() if line.strip()]
