"""On-device model smoke tests. Need CUDA + cached models: python3 -m pytest -m gpu"""
import pytest

pytestmark = pytest.mark.gpu

torch = pytest.importorskip("torch")
if not torch.cuda.is_available():
    pytest.skip("CUDA not available", allow_module_level=True)

TEXT = ("BÊN VAY: NGUYỄN VĂN ANH, CCCD số 001090012345. Người bảo lãnh: bà Khổng Thị Lan Hương. "
        "Bên vay có tiền sử điều trị viêm gan B, thu nhập 35.000.000 đồng/tháng.")


@pytest.fixture(scope="module")
def ner():
    from app import ai_ner
    return ai_ner.load(0)


@pytest.fixture(scope="module")
def llm():
    from app import ai_llm
    return ai_llm.LLM()


def test_ner_finds_vietnamese_names(ner):
    from app import ai_ner
    people = {e["text"] for e in ai_ner.raw(ner, TEXT) if e["group"] == "PERSON"}
    assert "NGUYỄN VĂN ANH" in people        # ALL-CAPS
    assert "Khổng Thị Lan Hương" in people   # rare surname, title "bà" excluded


def test_ner_offsets_match_text(ner):
    from app import ai_ner
    for e in ai_ner.raw(ner, TEXT):
        assert TEXT[e["start"]:e["end"]] == e["text"]


def test_llm_returns_parseable_contextual_entities(llm):
    ents = llm.raw_entities(TEXT)
    assert ents, "LLM output did not parse as JSON"
    by_label = {e.get("label"): e["text"] for e in ents}
    assert "viêm gan B" in by_label.get("Health", "")   # only the LLM layer catches this
    assert all(e["text"] in TEXT for e in ents if e.get("label") in ("Health", "IdentityNumber"))
