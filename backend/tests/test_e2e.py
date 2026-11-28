"""End to end with the real models: deep scan -> review -> two chat turns -> nothing raw ever leaves."""
import json
from pathlib import Path

import pytest
from conftest import parse_ndjson
from fastapi.testclient import TestClient

from app.main import app

pytestmark = pytest.mark.gpu
FX = Path(__file__).parent.parent / "fixtures"
client = TestClient(app)


@pytest.fixture
def models(monkeypatch, ner_model, llm_model):
    import app.main as m
    monkeypatch.setitem(m.MODELS, "ner", ner_model)
    monkeypatch.setitem(m.MODELS, "llm", llm_model)


def deep_scan(name):
    files = {"file": (name, (FX / name).read_bytes(), "application/pdf")}
    return client.post("/api/scan?mode=deep", files=files).json()


def chat(**body):
    r = client.post("/api/chat", json=body)
    assert r.status_code == 200, r.text
    return parse_ndjson(r.text)


def test_two_turns_never_leak_any_gold_value(models, audit_log):
    gold = json.loads((FX / "expected.json").read_text())["hop_dong_tin_dung.pdf"]
    s = deep_scan("hop_dong_tin_dung.pdf")
    assert s["mode"] == "deep"
    cid = s["conversation_id"]

    turn1 = chat(conversation_id=cid, attachment_id=s["attachment_id"], message="Tóm tắt hợp đồng này")
    turn2 = chat(conversation_id=cid,
                 message="Nguyễn Văn Anh bị viêm gan B thì có ảnh hưởng tới khoản vay không? Gọi 0912 345 678.")

    for events in (turn1, turn2):
        sent = json.dumps(events[-1]["payload"], ensure_ascii=False)
        for g in gold:
            assert g["text"] not in sent, g          # every label, both turns, full history re-sent
    q2 = turn2[0]["masked_message"]
    assert q2.startswith("[Customer_1] bị [Health_1]") and "[Phone_1]" in q2  # same placeholders as the document
    assert "Nguyễn Văn Anh" not in turn2[-1]["masked"] and "[Customer_1]" in turn2[-1]["masked"]
    assert "NGUYỄN VĂN ANH" in turn2[-1]["display"] or "Nguyễn Văn Anh" in turn2[-1]["display"]

    log = audit_log.read_text()
    assert all(g["text"] not in log for g in gold)
    assert [json.loads(line)["event"] for line in log.splitlines()] == ["scan", "chat", "chat"]


def test_local_assistant_answers_on_masked_text(models, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "ASSISTANT", "local")
    s = deep_scan("ho_so_nhan_su.pdf")
    events = chat(conversation_id=s["conversation_id"], attachment_id=s["attachment_id"],
                  message="Nhân viên này có vấn đề sức khỏe gì cần lưu ý?")
    done = events[-1]
    assert done["type"] == "done" and len([e for e in events if e["type"] == "delta"]) > 3  # really streamed
    assert "[" in done["masked"] and "Lò Văn Sơn" not in done["masked"]
    assert "tăng huyết áp" not in json.dumps(done["payload"], ensure_ascii=False)
