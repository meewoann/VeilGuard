from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

FX = Path(__file__).parent.parent / "fixtures"
client = TestClient(app)  # no `with` => lifespan (model loading) doesn't run; these tests need no GPU


def upload(name: str, data: bytes | None = None, ctype: str = "application/pdf"):
    return client.post("/api/scan", files={"file": (name, data if data is not None else (FX / name).read_bytes(), ctype)})


def test_health():
    assert client.get("/api/health").json() == {"ok": True}


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200 and "VeilGuard" in r.text


def test_config_without_models():
    cfg = client.get("/api/config").json()
    assert cfg["ner"] == "not_loaded" and cfg["llm"] == "not_loaded"


def test_scan_ok():
    body = upload("hop_dong_tin_dung.pdf").json()
    assert body["blocked"] is False
    assert len(body["pages"]) == 2 and "001090012345" in body["pages"][0]


def test_scan_txt_renamed_to_pdf():
    body = upload("fake.pdf", "Nguyễn Văn Anh 001090012345".encode(), "application/pdf").json()
    assert body == {"blocked": True, "reason": "Không phải file PDF"}


def test_scan_image_only_blocked():
    body = upload("scan_gia_lap.pdf").json()
    assert body["blocked"] is True and "scan" in body["reason"]
    assert "pages" not in body  # nothing leaks back either


def test_scan_password_blocked():
    assert upload("protected.pdf").json()["blocked"] is True


def test_scan_too_large(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 1000)
    body = upload("hop_dong_tin_dung.pdf").json()
    assert body["blocked"] is True and "quá lớn" in body["reason"]
