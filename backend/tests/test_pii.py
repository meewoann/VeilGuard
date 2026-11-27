import pytest

from app import pii
from app.entity import Entity


def E(label, text, full, source="ner", **kw):
    s = full.index(text)
    return Entity(label, text, s, s + len(text), source, **kw)


def test_merge_prefers_agreement_then_length_and_records_sources():
    t = "Bà Khổng Thị Lan Hương ký."
    a = E("Customer", "Khổng Thị Lan Hương", t, "ner")
    b = E("Customer", "Bà Khổng Thị Lan Hương", t, "llm")
    (m,) = pii.merge([a, b])
    assert m.text == "Bà Khổng Thị Lan Hương"  # both agree -> longer span wins
    assert m.sources == ("llm", "ner")


def test_merge_keeps_non_overlapping_from_every_layer():
    t = "Nguyễn Văn Anh, SĐT 0912345678"
    out = pii.merge([E("Customer", "Nguyễn Văn Anh", t, "ner"), E("Phone", "0912345678", t, "rule")])
    assert [e.label for e in out] == ["Customer", "Phone"]


def test_propagate_repeats_case_variants_and_short_forms():
    t = "BÊN VAY: NGUYỄN VĂN ANH.\nAnh Anh cam kết. Ký: Nguyễn Văn Anh. Gọi anh.nguyen@x.vn"
    out = pii.propagate(t, [E("Customer", "NGUYỄN VĂN ANH", t)])
    got = [(e.text, e.source, e.ref) for e in out]
    assert ("Nguyễn Văn Anh", "propagated", "NGUYỄN VĂN ANH") in got      # case variant
    assert ("Anh", "propagated", "NGUYỄN VĂN ANH") in got                 # "Anh Anh": title + given name
    assert t.index("Anh Anh") + 4 == [e for e in out if e.text == "Anh"][0].start  # only the name, not the title
    assert not any(e.start >= t.index("anh.nguyen") for e in out)         # email local part untouched


def test_propagate_links_bare_given_name_found_by_ner():
    t = "Bảo lãnh: Khổng Thị Lan Hương. Liên hệ chị Hương."
    full = E("Customer", "Khổng Thị Lan Hương", t)
    s = t.rindex("Hương")
    bare = Entity("Customer", "Hương", s, s + 5, "ner")
    out = {e.text: e for e in pii.propagate(t, [full, bare])}
    assert out["Hương"].ref == "Khổng Thị Lan Hương"


def test_page_mapping():
    text, starts = pii.join_pages(["trang một", "trang hai"])
    assert pii.page_of(starts, 0) == 1 and pii.page_of(starts, text.index("trang hai")) == 2


def test_rules_only_fallback_reports_layers():
    ents, info = pii.detect("Họ và tên: Nguyễn Văn Anh. CCCD 001090012345", ner=None)
    assert info == {"mode": "fast", "layers": ["rule"]}
    assert {e.label for e in ents} == {"Customer", "IdentityNumber"}  # surname fallback active without NER


# ---------------------------------------------------------------- with the real NER model

@pytest.fixture(scope="module")
def evaluation():
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("CUDA not available")
    import eval_layers
    from app import ai_ner
    ner = ai_ner.load(0)
    fixtures = eval_layers.load_fixtures()
    return eval_layers, fixtures, ner


@pytest.mark.gpu
def test_fast_mode_recall_targets(evaluation):
    ev, fixtures, ner = evaluation
    r = ev.score(fixtures, lambda t: pii.detect(t, ner)[0])
    assert r["by_label"]["Customer"] >= 0.95
    for label in ("IdentityNumber", "Phone", "Email", "BankAccount"):
        assert r["by_label"][label] == 1.0, label
    assert r["recall"] >= 0.95 and r["precision"] >= 0.9


@pytest.mark.gpu
def test_ai_layer_adds_over_rules(evaluation):
    ev, fixtures, ner = evaluation
    rules_only = ev.score(fixtures, ev.combos(None)["rules"])
    fast = ev.score(fixtures, lambda t: pii.detect(t, ner)[0])
    assert fast["by_label"]["Customer"] > rules_only["by_label"]["Customer"]


@pytest.mark.gpu
def test_non_sensitive_report_has_no_people_or_ids(evaluation):
    _, fixtures, ner = evaluation
    text = next(t for name, t, _ in fixtures if name == "bao_cao_khong_nhay_cam.pdf")
    labels = {e.label for e in pii.detect(text, ner)[0]}
    assert not labels & {"Customer", "IdentityNumber", "Phone", "Email", "BankAccount"}
