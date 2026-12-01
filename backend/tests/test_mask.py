import pytest

from app import pii
from app.entity import Entity
from app.mask import Vault, apply_overrides, mask_words, normalize


def ents_for(text, *pairs, source="rule"):
    out = []
    for label, value in pairs:
        s = text.index(value)
        out.append(Entity(label, value, s, s + len(value), source))
    return out


def test_round_trip_and_reading_order_numbering():
    t = "Bên vay Nguyễn Văn Anh, SĐT 0912 345 678. Bảo lãnh: Trần Thị Bích Ngọc."
    v = Vault()
    m = v.mask(t, ents_for(t, ("Customer", "Nguyễn Văn Anh"), ("Phone", "0912 345 678"),
                           ("Customer", "Trần Thị Bích Ngọc")))
    assert m == "Bên vay [Customer_1], SĐT [Phone_1]. Bảo lãnh: [Customer_2]."
    assert v.unmask(m) == t


def test_consistent_across_messages_and_formats():
    v = Vault()
    t1 = "Gọi 0912 345 678 cho NGUYỄN VĂN ANH"
    t2 = "Số 0912345678 của Nguyễn Văn Anh"
    m1 = v.mask(t1, ents_for(t1, ("Phone", "0912 345 678"), ("Customer", "NGUYỄN VĂN ANH")))
    m2 = v.mask(t2, ents_for(t2, ("Phone", "0912345678"), ("Customer", "Nguyễn Văn Anh")))
    assert m1 == "Gọi [Phone_1] cho [Customer_1]" and m2 == "Số [Phone_1] của [Customer_1]"
    assert normalize("Phone", "0912.345-678") == "0912345678"


def test_short_form_reuses_full_name_placeholder():
    t = "NGUYỄN VĂN ANH vay. Anh Anh cam kết."
    s = t.rindex("Anh")
    ents = ents_for(t, ("Customer", "NGUYỄN VĂN ANH")) + [
        Entity("Customer", "Anh", s, s + 3, "propagated", ref="NGUYỄN VĂN ANH")]
    v = Vault()
    assert v.mask(t, ents) == "[Customer_1] vay. Anh [Customer_1] cam kết."
    assert v.unmask("**[Customer_1]** đủ điều kiện") == "**NGUYỄN VĂN ANH** đủ điều kiện"


def test_unmask_ignores_the_case_a_model_writes():
    v = Vault()
    v.placeholder("Customer", "Nguyễn Văn Anh")
    assert v.unmask("[CUSTOMER_1], [customer_1], [CUSTOMER_2]") == "Nguyễn Văn Anh, Nguyễn Văn Anh, [CUSTOMER_2]"


def test_unknown_placeholder_left_alone():
    assert Vault().unmask("[Customer_9] và [Foo_1]") == "[Customer_9] và [Foo_1]"


def test_known_values_masked_in_typed_follow_up():
    v = Vault()
    t = "Hợp đồng của NGUYỄN VĂN ANH, SĐT 0912 345 678."
    v.mask(t, ents_for(t, ("Customer", "NGUYỄN VĂN ANH"), ("Phone", "0912 345 678")))
    follow = "nguyễn văn anh có đủ điều kiện vay không? gọi 0912 345 678"
    known = v.known_entities(follow)
    assert v.mask(follow, pii.merge(known)) == "[Customer_1] có đủ điều kiện vay không? gọi [Phone_1]"


def test_known_bare_given_name_needs_a_title():
    v = Vault()
    t = "Khổng Thị Lan Hương. Chị Hương ký."
    s = t.rindex("Hương")
    v.mask(t, ents_for(t, ("Customer", "Khổng Thị Lan Hương")) +
           [Entity("Customer", "Hương", s, s + 5, "ner", ref="Khổng Thị Lan Hương")])
    assert [e.text for e in v.known_entities("Chị Hương ổn không? Hương vị món này ngon.")] == ["Hương"]


def test_overrides_disable_add_and_validate():
    t = "Nguyễn Văn Anh làm ở Công ty Minh Phát"
    ents = ents_for(t, ("Customer", "Nguyễn Văn Anh"))
    s = t.index("Minh Phát")
    out = apply_overrides(t, ents, {"disabled": [ents[0].id],
                                    "added": [{"label": "Sensitive", "start": s, "end": s + 9}]})
    assert [(e.label, e.text, e.source) for e in out] == [("Sensitive", "Minh Phát", "user")]
    for bad in ({"label": "Customer", "start": 5, "end": 999}, {"label": "Nope", "start": 0, "end": 3}):
        with pytest.raises(ValueError):
            apply_overrides(t, ents, {"added": [bad]})


@pytest.mark.gpu
def test_no_gold_value_leaks_in_fast_mode(docs, ner_model):
    """Fast mode: nothing from expected.json survives masking, except LLM-only labels."""
    import eval_layers
    for name, text, gold in docs:
        masked = Vault().mask(text, pii.detect(text, ner_model)[0])
        for g in gold:
            if g["label"] not in eval_layers.CONTEXT_LABELS:
                assert g["text"] not in masked, (name, g)


@pytest.mark.gpu
def test_no_gold_value_leaks_in_deep_mode(docs, deep_results):
    """The most important test: in deep mode no gold value of ANY label survives masking."""
    for name, _, gold in docs:
        text, ents, _ = deep_results[name]
        masked = Vault().mask(text, ents)
        for g in gold:
            assert g["text"] not in masked, (name, g)


def test_clicked_placeholders_stay_and_text_around_them_is_masked():
    v = Vault()
    v.placeholder("Customer", "Nguyễn Văn Anh")
    text = "Hỏi [Customer_1] và [Customer_9], bà Trần Thị Bình."
    hidden = v.hide(text)
    assert len(hidden) == len(text) and "[Customer_1]" not in hidden and "[Customer_9]" in hidden  # only known ones are blanked
    s = text.index("[Customer_1]")
    wide = Entity("Customer", text[s:], s, len(text), "ner")  # a detector that swallowed the token
    inside = Entity("Customer", "Customer_1", s + 1, s + 11, "llm")
    out = v.outside(text, [inside, wide])
    assert [e.text for e in out] == ["và [Customer_9], bà Trần Thị Bình"]
    masked = v.mask(text, out)
    assert "[Customer_1]" in masked and "Trần Thị Bình" not in masked


def test_own_words_are_always_masked():
    text = "Ông Trần Sao Mai làm Dự án Sao Mai cho acme, ACMEX."
    s = text.index("Dự án") + 6
    ents = [Entity("Customer", "Sao Mai", s, s + 7, "ner")]  # the detector saw only part of the word
    out = mask_words(text, ents, ["Dự án Sao Mai", "ACME"])
    masked = Vault().mask(text, out)
    assert "Dự án Sao Mai" not in masked and "acme" not in masked and "ACMEX" in masked and "[Sensitive_1]" in masked
    inside = [Entity("Address", "số 5 phố ACME", 0, 13, "ner")]
    assert mask_words("số 5 phố ACME", inside, ["ACME"]) == inside  # already masked as part of something longer
    assert mask_words(text, ents, []) == ents
