"""LLM layer logic that needs no GPU: parsing, anti-hallucination validation, chunking."""
from app import ai_llm


def test_parse_tolerates_truncated_and_noisy_output():
    raw = 'Đây là kết quả: {"entities":[{"label":"Customer","text":"Lò Văn Sơn"},{"label":"Phone","text":"09'
    assert ai_llm.parse(raw) == [("Customer", "Lò Văn Sơn")]
    assert ai_llm.parse('{"entities": []}') == []
    assert ai_llm.parse("Xin lỗi, tôi không thể") is None  # nothing parseable -> counted as parse failure
    assert ai_llm.parse('{"entities":[{"label":"Customer","text":"A \\"B\\""}]}') == [("Customer", 'A "B"')]


def test_parse_line_format():
    raw = 'Customer: Lò Văn Sơn\n- Phone: "0912 345 678"\nHealth: tăng huyết áp\nghi chú lạc đề'
    assert ai_llm.parse(raw) == [("Customer", "Lò Văn Sơn"), ("Phone", "0912 345 678"), ("Health", "tăng huyết áp")]
    assert ai_llm.parse("KHÔNG") == [] and ai_llm.parse("Không.") == []


def test_validate_drops_invented_spans():
    chunk = "Bên vay: Lò Văn Sơn, CCCD 014088007788."
    out = ai_llm.validate(chunk, 100, [
        ("Customer", "Lò Văn Sơn"),
        ("Customer", "Nguyễn Văn Bịa"),          # not in the text -> hallucination, dropped
        ("IdentityNumber", "014 088 007 788"),   # paraphrased formatting -> not verbatim, dropped
        ("Phone", "x"),                          # too short
    ])
    assert [(e.label, e.text, e.start, e.source) for e in out] == [("Customer", "Lò Văn Sơn", 109, "llm")]


def test_validate_relabels_bad_format_and_unknown_labels_as_sensitive():
    chunk = "MST 8012345678. Mật khẩu: abc123. SĐT 0912 345 678"
    out = {e.text: e.label for e in ai_llm.validate(chunk, 0, [
        ("TaxCode", "MST 8012345678"), ("Password", "abc123"), ("Phone", "0912 345 678")])}
    assert out == {"MST 8012345678": "Sensitive", "abc123": "Sensitive", "0912 345 678": "Phone"}


def test_validate_maps_every_occurrence():
    chunk = "viêm gan B ... điều trị viêm gan B"
    assert [e.start for e in ai_llm.validate(chunk, 0, [("Health", "viêm gan B")])] == [0, chunk.rindex("viêm")]


def test_validate_splits_merged_items_into_verbatim_parts():
    chunk = "Chẩn đoán: sỏi thận hai bên, kèm theo đái tháo đường type 2."
    got = ai_llm.validate(chunk, 0, [("Health", "sỏi thận hai bên, đái tháo đường type 2"),
                                     ("Health", "viêm gan và sỏi thận hai bên")])  # 'viêm gan' isn't in the text
    assert sorted({e.text for e in got}) == ["sỏi thận hai bên", "đái tháo đường type 2"]
    assert all(chunk[e.start:e.end] == e.text for e in got)


def test_chunks_cover_text_with_one_line_overlap(monkeypatch):
    monkeypatch.setattr(ai_llm, "CHUNK_CHARS", 70)  # ~3 lines per chunk
    text = "".join(f"dòng số {i} có nội dung\n" for i in range(8))
    pieces = ai_llm.chunks(text)
    assert all(text[o:o + len(c)] == c for o, c in pieces)          # offsets are exact
    assert pieces[0][0] == 0 and pieces[-1][0] + len(pieces[-1][1]) == len(text)  # full coverage
    for (o1, c1), (o2, _) in zip(pieces, pieces[1:]):
        assert o2 < o1 + len(c1)                                       # consecutive chunks overlap


def test_fast_profile_falls_back_when_llamacpp_missing(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "app.ai_llm_gguf", None)  # makes the import raise ImportError
    monkeypatch.setattr(ai_llm, "LLM", lambda: "transformers-model")
    previous = ai_llm.PROFILE
    try:
        ai_llm.apply_profile("fast")
        assert ai_llm.load() == "transformers-model"
        assert ai_llm.PROFILE == "hf-fast" and ai_llm.PROMPT_LOOKUP == 20  # still the AI layer, just slower
    finally:
        ai_llm.apply_profile(previous)


def test_unknown_profile_rejected():
    import pytest
    with pytest.raises(ValueError):
        ai_llm.apply_profile("turbo")


def test_health_and_income_need_context():
    """The small model loops on an English CV and calls degree and skill names health: a medical word must be close by."""
    cv = "Turns AI models into working software. B.Eng., Robot and Artificial Intelligence. CI/CD with Docker deployment."
    assert ai_llm.validate(cv, 0, [("Health", "AI models"), ("Health", "B.Eng"), ("Health", "Docker deployment"), ("Income", "working software")]) == []
    note = "My doctor diagnosed type 2 diabetes. Salary: 38,000,000 VND per month. Bác sĩ kết luận em bị rối loạn ăn uống."
    kept = {e.text for e in ai_llm.validate(note, 0, [("Health", "type 2 diabetes"), ("Income", "38,000,000 VND per month"), ("Health", "rối loạn ăn uống")])}
    assert kept == {"type 2 diabetes", "38,000,000 VND per month", "rối loạn ăn uống"}
    assert ai_llm.validate("Ông Tim ở Ho Chi Minh City, optimising models.", 0, [("Health", "optimising models")]) == []
