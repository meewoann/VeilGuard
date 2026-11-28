"""Chat flow without GPU: rules-only detection + the deterministic echo assistant."""
import json
from pathlib import Path

import pytest
from conftest import parse_ndjson
from fastapi.testclient import TestClient

from app.main import app

FX = Path(__file__).parent.parent / "fixtures"
client = TestClient(app)


def scan(name="hop_dong_tin_dung.pdf", **form):
    files = {"file": (name, (FX / name).read_bytes(), "application/pdf")}
    return client.post("/api/scan", files=files, data=form).json()


def chat(**body):
    r = client.post("/api/chat", json=body)
    return r, (parse_ndjson(r.text) if r.status_code == 200 else None)


def test_chat_with_attachment_masks_document_and_restores_display():
    s = scan()
    r, events = chat(conversation_id=s["conversation_id"], attachment_id=s["attachment_id"],
                     message="Tóm tắt hợp đồng của bên vay")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    kinds = [e["type"] for e in events]
    assert kinds[0] == "meta" and kinds[-1] == "done" and "delta" in kinds
    done = events[-1]
    sent = json.dumps(done["payload"], ensure_ascii=False)
    for raw in ("001090012345", "079192004567", "0912 345 678", "anh.nguyen90@gmail.com", "0123 4567 8910"):
        assert raw not in sent, raw                                   # nothing raw went to the "AI"
    assert "[IdentityNumber_1]" in sent and "<tài liệu>" in sent
    assert "".join(e["text"] for e in events if e["type"] == "delta") == done["masked"]
    assert "[IdentityNumber_1]" in done["masked"] and "001090012345" in done["display"]  # 👁 restores locally


def test_typed_follow_up_with_known_values_is_masked():
    s = scan()
    cid = s["conversation_id"]
    chat(conversation_id=cid, attachment_id=s["attachment_id"], message="Tóm tắt")
    r, events = chat(conversation_id=cid, message="CCCD 001090012345 và số 0912345678 có hợp lệ không?")
    meta, done = events[0], events[-1]
    assert meta["masked_message"] == "CCCD [IdentityNumber_1] và số [Phone_1] có hợp lệ không?"
    assert len(done["payload"]["messages"]) == 3  # user(doc) + assistant + user: history re-sent masked
    assert all("001090012345" not in m["content"] for m in done["payload"]["messages"])


def test_overrides_from_review_are_applied():
    s = scan()
    cccd = next(e for e in s["entities"] if e["text"] == "001090012345")
    p = client.post("/api/preview", json={"attachment_id": s["attachment_id"],
                                          "overrides": {"disabled": [cccd["id"]]}}).json()
    assert "001090012345" in p["masked_preview"] and p["count"] == len(s["entities"]) - 1
    text = "\n\n".join(s["pages"])  # "Minh Phát" isn't detected: the user adds it manually
    st = text.index("Minh Phát")
    p2 = client.post("/api/preview", json={"attachment_id": s["attachment_id"], "overrides": {
        "added": [{"label": "Sensitive", "start": st, "end": st + len("Minh Phát")}]}}).json()
    assert "Minh Phát" not in p2["masked_preview"] and "[Sensitive_1]" in p2["masked_preview"]


def test_preview_does_not_consume_placeholders():
    s = scan()
    for _ in range(2):
        p = client.post("/api/preview", json={"attachment_id": s["attachment_id"]}).json()
        assert p["masked_preview"] == s["masked_preview"]


def test_bad_requests_rejected():
    s = scan()
    other = scan()
    r, _ = chat(conversation_id=other["conversation_id"], attachment_id=s["attachment_id"], message="x")
    assert r.status_code == 404                                   # attachment belongs to another conversation
    r, _ = chat(attachment_id=s["attachment_id"], message="x",
                overrides={"added": [{"label": "Customer", "start": 0, "end": 10**6}]})
    assert r.status_code == 400                                   # override offsets re-validated server-side
    r, _ = chat(message="   ")
    assert r.status_code == 400
    r, events = chat(conversation_id="forged", message="xin chào")
    assert r.status_code == 200 and events[0]["conversation_id"] != "forged"


def test_leak_guard_blocks_before_sending(monkeypatch):
    import app.main as m
    s = scan()
    real_mask = m.Vault.mask
    monkeypatch.setattr(m.Vault, "mask", lambda self, text, ents: real_mask(self, text, ents) + " 001090012345")
    r, _ = chat(conversation_id=s["conversation_id"], attachment_id=s["attachment_id"], message="Tóm tắt")
    assert r.status_code == 422 and "IdentityNumber" in r.json()["detail"]
    assert m.HISTORY.get(s["conversation_id"]) in (None, [])      # nothing was recorded as sent


def test_detection_failure_on_message_blocks(monkeypatch):
    import app.main as m

    def boom(*a, **k):
        raise RuntimeError("model crashed")
    monkeypatch.setattr(m.pii, "detect", boom)
    r, _ = chat(message="Nguyễn Văn Anh CCCD 001090012345")
    assert r.status_code == 503


def test_audit_log_has_counts_but_no_values(audit_log):
    s = scan()
    chat(conversation_id=s["conversation_id"], attachment_id=s["attachment_id"], message="Gọi 0912 345 678")
    rows = [json.loads(line) for line in audit_log.read_text().splitlines()]
    assert [r["event"] for r in rows] == ["scan", "chat"]
    assert rows[0]["labels"]["IdentityNumber"] == 2 and rows[0]["mode"] == "fast"
    raw = audit_log.read_text()
    for value in ("001090012345", "0912 345 678", "Nguyễn", "NGUYỄN", "Khổng", "anh.nguyen90"):
        assert value not in raw, value


def test_config_reports_assistant_mode():
    assert client.get("/api/config").json()["assistant"] == "echo"


@pytest.mark.parametrize("q", ["", "Hợp đồng có rủi ro gì?"])
def test_echo_quotes_only_placeholders(q):
    s = scan()
    _, events = chat(conversation_id=s["conversation_id"], attachment_id=s["attachment_id"], message=q)
    reply = events[-1]["masked"]
    assert "AI giả lập" in reply and "[Customer_1]" in reply and "NGUYỄN" not in reply
