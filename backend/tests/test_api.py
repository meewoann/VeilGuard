import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app

FX = Path(__file__).parent.parent / "fixtures"
client = TestClient(app)  # no `with` => lifespan (model loading) doesn't run; these tests need no GPU


def upload(name: str, data: bytes | None = None, ctype: str = "application/pdf", conversation_id=None, mode="fast"):
    payload = data if data is not None else (FX / name).read_bytes()
    form = {"conversation_id": conversation_id} if conversation_id else {}
    return client.post(f"/api/scan?mode={mode}", files={"file": (name, payload, ctype)}, data=form)


def test_health():
    assert client.get("/api/health").json() == {"ok": True}


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200 and "VeilGuard" in r.text


def test_pages_have_clean_addresses():
    assert "VeilGuard Chat" in client.get("/chat").text
    assert client.get("/anonymize").status_code == 200 and client.get("/chat.html").status_code == 200
    assert client.get("/nothing").status_code == 404 and client.get("/local").status_code in (307, 404)


def test_config_without_models():
    cfg = client.get("/api/config").json()
    assert cfg["ner"] == "not_loaded" and cfg["llm"] == "not_loaded"


def test_scan_ok_rules_only_without_models():
    body = upload("hop_dong_tin_dung.pdf").json()
    assert body["blocked"] is False
    assert len(body["pages"]) == 2 and "001090012345" in body["pages"][0]
    assert body["mode"] == "fast" and body["layers"] == ["rule"]  # honest about what ran
    cccd = next(e for e in body["entities"] if e["text"] == "001090012345")
    assert cccd["label"] == "IdentityNumber" and cccd["page"] == 1 and cccd["sources"] == ["rule"]
    assert "001090012345" not in body["masked_preview"] and "[IdentityNumber_1]" in body["masked_preview"]
    assert body["stats"]["IdentityNumber"] == 2


def test_scan_deep_without_llm_says_fast_with_warning():
    body = upload("hop_dong_tin_dung.pdf", mode="deep").json()
    assert body["mode_requested"] == "deep" and body["mode"] == "fast"
    assert any("LLM" in w for w in body["warnings"])


def test_conversation_ids_issued_by_server_and_preview_has_no_side_effects():
    first = upload("hop_dong_tin_dung.pdf").json()
    again = upload("hop_dong_tin_dung.pdf", conversation_id=first["conversation_id"]).json()
    assert again["conversation_id"] == first["conversation_id"]
    assert again["masked_preview"] == first["masked_preview"]  # preview didn't consume placeholders
    assert again["attachment_id"] != first["attachment_id"]
    forged = upload("hop_dong_tin_dung.pdf", conversation_id="attacker-chosen").json()
    assert forged["conversation_id"] != "attacker-chosen"


def test_detection_error_blocks_file(monkeypatch):
    import app.main as m

    def boom(*a, **k):
        raise RuntimeError("model crashed")
    monkeypatch.setattr(m.pii, "detect", boom)
    body = upload("hop_dong_tin_dung.pdf").json()
    assert body["blocked"] is True and "pages" not in body


def test_scan_txt_renamed_to_pdf():
    body = upload("fake.pdf", "Nguyễn Văn Anh 001090012345".encode(), "application/pdf").json()
    assert body == {"blocked": True, "reason": "Không phải file PDF"}


def test_scan_image_only_blocked():
    body = upload("scan_khong_doc_duoc.pdf").json()
    assert body["blocked"] is True and "scan" in body["reason"]
    assert "pages" not in body  # nothing leaks back either


def test_scan_password_blocked():
    assert upload("protected.pdf").json()["blocked"] is True


def test_scan_too_large(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 1000)
    body = upload("hop_dong_tin_dung.pdf").json()
    assert body["blocked"] is True and "quá lớn" in body["reason"]


@pytest.mark.gpu
def test_scan_with_ner_layer(monkeypatch, ner_model):
    import app.main as m
    monkeypatch.setitem(m.MODELS, "ner", ner_model)
    body = upload("hop_dong_tin_dung.pdf").json()
    assert body["layers"] == ["rule", "ner"]
    names = {e["text"]: e for e in body["entities"] if e["label"] == "Customer"}
    assert "ner" in names["Khổng Thị Lan Hương"]["sources"]
    for raw in ("NGUYỄN VĂN ANH", "Khổng Thị Lan Hương", "Anh Anh", "chị Hương", "Phạm Quốc Bảo"):
        assert raw not in body["masked_preview"], raw


@pytest.mark.gpu
def test_scan_deep_mode_end_to_end(monkeypatch, ner_model, llm_model):
    import app.main as m
    monkeypatch.setitem(m.MODELS, "ner", ner_model)
    monkeypatch.setitem(m.MODELS, "llm", llm_model)
    body = upload("hop_dong_tin_dung.pdf", mode="deep").json()
    assert body["mode"] == "deep" and body["layers"] == ["rule", "ner", "llm"] and body["warnings"] == []
    assert {"Health", "Income"} <= set(body["stats"])
    for raw in ("viêm gan B", "35.000.000 đồng/tháng", "NGUYỄN VĂN ANH", "001090012345"):
        assert raw not in body["masked_preview"], raw


def test_scan_deep_timeout_returns_fast_with_warning(monkeypatch):
    import app.main as m
    from app import ai_llm

    class SlowLLM:
        def detect(self, text, deadline=None):
            raise ai_llm.DeadlineExceeded("deep scan quá thời gian (0/4 đoạn)")
    monkeypatch.setitem(m.MODELS, "llm", SlowLLM())
    body = upload("hop_dong_tin_dung.pdf", mode="deep").json()
    assert body["blocked"] is False and body["mode"] == "fast"
    assert any("quá thời gian" in w for w in body["warnings"])
    assert "001090012345" not in body["masked_preview"]


def test_clicked_placeholder_reaches_the_ai_as_it_is():
    d = upload("hop_dong_tin_dung.pdf").json()
    r = client.post("/api/chat", json={"conversation_id": d["conversation_id"], "attachment_id": d["attachment_id"],
                                       "message": "CCCD [IdentityNumber_1] và [IdentityNumber_1] của ai, gọi 0987 654 321?"})
    meta = json.loads(r.text.splitlines()[0])
    assert meta["masked_message"].startswith("CCCD [IdentityNumber_1] và [IdentityNumber_1] của ai, gọi [Phone_")


def test_chat_can_be_open(monkeypatch):
    """VEILGUARD_REQUIRE_LOGIN=0, like REQUIRE_LOGIN = "0" on the public site: no account needed."""
    monkeypatch.setattr(config, "REQUIRE_LOGIN", False)
    assert client.get("/api/me").json()["required"] is False and client.get("/api/me").json()["providers"]
    r = client.post("/api/chat", json={"scan": "fast", "messages": [{"role": "user", "content": "Hỏi về [Customer_1]"}]})
    assert json.loads(r.text.splitlines()[-1]) == {"type": "done", "truncated": False}


def test_anyone_can_sign_up_on_the_dev_server():
    """Same rules and answers as proxy/auth.js handleRegister."""
    r = client.post("/api/register", json={"username": " Dev.User ", "password": "matkhau-dai"})
    assert r.json() == {"username": "dev.user"} and client.get("/api/me").json()["username"] == "dev.user"
    assert client.post("/api/chat", json={"scan": "fast", "messages": [{"role": "user", "content": "x"}]}).status_code == 200
    client.post("/api/logout")
    assert client.post("/api/register", json={"username": "dev.user", "password": "khac-hoan-toan"}).json()["error"] == "username_taken"
    assert client.post("/api/register", json={"username": "admin1", "password": "chiem-tai-khoan"}).status_code == 409
    assert client.post("/api/register", json={"username": "có dấu", "password": "matkhau-dai"}).json()["error"] == "bad_username"
    assert client.post("/api/register", json={"username": "short.pass", "password": "1234567"}).json()["error"] == "weak_password"
    assert client.post("/api/login", json={"username": "dev.user", "password": "matkhau-dai"}).status_code == 200
    client.post("/api/logout")


def test_browser_chat_works_on_the_dev_server():
    """Same NDJSON as the Cloudflare proxy, so the default page chats under `make dev` (after logging in)."""
    assert client.post("/api/chat", json={"messages": [{"role": "user", "content": "x"}]}).json()["error"] == "login_required"
    assert client.post("/api/login", json={"username": "admin1", "password": "sai"}).status_code == 401
    assert client.post("/api/login", json={"username": "Admin1", "password": "admintest1"}).json() == {"username": "admin1"}
    assert client.get("/api/me").json()["username"] == "admin1" and client.get("/api/me").json()["providers"]
    assert client.post("/api/chat", json={"messages": [{"role": "user", "content": "x"}], "own": {"key": "k"}}).status_code == 501  # never a cloud call
    r = client.post("/api/chat", json={"scan": "fast", "messages": [{"role": "user", "content": "Hỏi về [Customer_1]"}]})
    events = [json.loads(x) for x in r.text.splitlines()]
    assert "ndjson" in r.headers["content-type"]
    assert events[0]["type"] == "provider" and events[-1] == {"type": "done", "truncated": False}
    assert "[Customer_1]" in "".join(e["text"] for e in events if e["type"] == "delta")
    for bad in ([], [{"role": "system", "content": "x"}], [{"role": "assistant", "content": "x"}]):
        assert client.post("/api/chat", json={"messages": bad}).status_code == 400
    client.post("/api/logout")
    assert client.get("/api/me").json()["username"] is None


def test_deleted_conversation_is_forgotten():
    import app.main as m
    d, other = upload("hop_dong_tin_dung.pdf").json(), upload("hop_dong_tin_dung.pdf").json()
    cid = d["conversation_id"]
    client.post("/api/chat", json={"conversation_id": cid, "attachment_id": d["attachment_id"], "message": "Tóm tắt"})
    assert client.delete(f"/api/conversations/{cid}").status_code == 204
    assert cid not in m.VAULTS and cid not in m.HISTORY and d["attachment_id"] not in m.ATTACHMENTS
    assert client.post("/api/preview", json={"attachment_id": d["attachment_id"]}).status_code == 404
    assert client.post("/api/preview", json={"attachment_id": other["attachment_id"]}).status_code == 200  # only that one
    assert client.delete("/api/conversations/unknown").status_code == 204
