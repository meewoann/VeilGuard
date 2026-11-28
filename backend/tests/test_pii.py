import pytest

from app import ai_llm, pii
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
    assert info == {"mode": "fast", "layers": ["rule"], "warnings": []}
    assert {e.label for e in ents} == {"Customer", "IdentityNumber"}  # surname fallback active without NER


def test_titles_stripped_so_one_person_gets_one_placeholder():
    from app.mask import Vault
    t = "Người bảo lãnh: bà Khổng Thị Lan Hương. Ký: Khổng Thị Lan Hương. Liên hệ chị Hương."
    llm = FakeLLM([E("Customer", "bà Khổng Thị Lan Hương", t, "llm"), E("Customer", "chị Hương", t, "llm")])
    ents, _ = pii.detect(t, llm=llm)
    assert [e.text for e in ents] == ["Khổng Thị Lan Hương", "Khổng Thị Lan Hương", "Hương"]
    assert Vault().mask(t, ents) == "Người bảo lãnh: bà [Customer_1]. Ký: [Customer_1]. Liên hệ chị [Customer_1]."


def test_merge_prefers_specific_label_over_sensitive():
    t = "Mã số thuế: MST 8012345678."
    out = pii.merge([E("Sensitive", "MST 8012345678", t, "llm"), E("TaxCode", "8012345678", t, "rule")])
    assert [(e.label, e.text) for e in out] == [("TaxCode", "8012345678")]


class FakeLLM:
    def __init__(self, result=None, error=None):
        self.result, self.error = result or [], error

    def detect(self, text, deadline=None):
        if self.error:
            raise self.error
        return self.result


def test_deep_mode_adds_llm_entities_and_reports_layers():
    t = "Bên vay có tiền sử viêm gan B."
    ents, info = pii.detect(t, llm=FakeLLM([E("Health", "viêm gan B", t, "llm")]))
    assert info["mode"] == "deep" and info["layers"] == ["rule", "llm"]
    assert [(e.label, e.text, e.sources) for e in ents] == [("Health", "viêm gan B", ("llm",))]


@pytest.mark.parametrize("error", [ai_llm.DeadlineExceeded("quá thời gian"), RuntimeError("CUDA out of memory")])
def test_llm_failure_falls_back_to_fast_and_says_so(error):
    ents, info = pii.detect("CCCD 001090012345", llm=FakeLLM(error=error))
    assert info["mode"] == "fast" and "llm" not in info["layers"] and info["warnings"]
    assert [e.label for e in ents] == ["IdentityNumber"]  # fast result still masks


def test_ner_only_address_flagged_when_llm_disagrees():
    t = "Cửa hàng số 1 Lê Lợi, TP Huế. Địa chỉ: Số 12 ngõ 34 Kim Mã, Hà Nội"
    shop = E("Address", "số 1 Lê Lợi, TP Huế", t, "ner")
    home = E("Address", "Số 12 ngõ 34 Kim Mã, Hà Nội", t, "ner")
    # NER isn't loaded here, so feed its spans through merge/flag directly
    flagged = {e.text: e.score for e in pii.flag_disagreements(pii.merge([shop, home] + [
        E("Address", "Số 12 ngõ 34 Kim Mã, Hà Nội", t, "llm")]))}
    assert flagged["số 1 Lê Lợi, TP Huế"] == pii.UNCERTAIN       # still masked, but marked for review
    assert flagged["Số 12 ngõ 34 Kim Mã, Hà Nội"] > pii.UNCERTAIN  # NER + LLM agree


# ---------------------------------------------------------------- with the real models (shared via conftest)

@pytest.mark.gpu
def test_fast_mode_recall_targets(docs, ner_model):
    import eval_layers as ev
    r = ev.score(docs, lambda t: pii.detect(t, ner_model)[0])
    assert r["by_label"]["Customer"] >= 0.95
    for label in ("IdentityNumber", "Phone", "Email", "BankAccount"):
        assert r["by_label"][label] == 1.0, label
    assert r["recall"] >= 0.95 and r["precision"] >= 0.9


@pytest.mark.gpu
def test_ai_layer_adds_over_rules(docs, ner_model):
    import eval_layers as ev
    rules_only = ev.score(docs, ev.combos(None)["rules"])
    fast = ev.score(docs, lambda t: pii.detect(t, ner_model)[0])
    assert fast["by_label"]["Customer"] > rules_only["by_label"]["Customer"]


@pytest.mark.gpu
def test_non_sensitive_report_has_no_people_or_ids(docs, ner_model):
    text = next(t for name, t, _ in docs if name == "bao_cao_khong_nhay_cam.pdf")
    labels = {e.label for e in pii.detect(text, ner_model)[0]}
    assert not labels & {"Customer", "IdentityNumber", "Phone", "Email", "BankAccount"}


@pytest.mark.gpu
def test_deep_mode_recall_targets(docs, deep_results):
    import eval_layers as ev
    by_text = {text: ents for text, ents, _ in deep_results.values()}
    r = ev.score(docs, by_text.__getitem__)  # reuse the session's deep scan instead of re-running the LLM
    assert r["recall_all"] >= 0.95 and r["precision"] >= 0.9
    for label in ("IdentityNumber", "Phone", "Email", "BankAccount"):
        assert r["by_label"][label] == 1.0, label
    assert r["by_label"]["Health"] >= 0.9 and r["by_label"]["Income"] >= 0.9


@pytest.mark.gpu
def test_deep_mode_catches_context_only_items(deep_results):
    text, ents, info = deep_results["hop_dong_tin_dung.pdf"]
    assert info["mode"] == "deep" and info["layers"] == ["rule", "ner", "llm"] and not info["warnings"]
    got = {(e.label, e.text) for e in ents}
    assert ("Health", "viêm gan B") in got and ("Income", "35.000.000 đồng/tháng") in got
    anh = text.index("Anh Anh") + 4  # short reference to the borrower
    assert any(e.label == "Customer" and e.start <= anh < e.end for e in ents)


@pytest.mark.gpu
def test_deep_mode_leaves_public_places_alone(deep_results):
    text, ents, _ = deep_results["bao_cao_khong_nhay_cam.pdf"]
    masked = {e.text for e in ents if e.score > pii.UNCERTAIN}
    for public in ("Bệnh viện Bạch Mai", "Hà Nội", "Vietcombank", "Đà Nẵng"):
        assert not any(public in m for m in masked), public
    assert all(e.score <= pii.UNCERTAIN for e in ents)  # anything left is flagged for the user, not trusted
