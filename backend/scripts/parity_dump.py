"""Dump what the Python pipeline produces on the fixtures, so the browser port (frontend/local/) can be checked
against it: node --test frontend/tests/. Runs on CPU (NER only; LLM candidates come from the gold spans through
validate(), which exercises the same merge path without the GPU).

Run: .venv/bin/python backend/scripts/parity_dump.py  -> frontend/tests/parity.json (gitignored, fake data)
"""
import base64
import copy
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app import ai_llm, ai_ner, assistant, docs as readers, pii, rules  # noqa: E402
from distill.prompt import SYSTEM as LLM_PROMPT  # noqa: E402
from app.mask import Vault, apply_overrides, mask_words  # noqa: E402
from app.entity import Entity  # noqa: E402
from app import ocr  # noqa: E402
from app.pdf import PdfError, extract_text  # noqa: E402
from scripts.eval_layers import load_fixtures  # noqa: E402

OUT = ROOT / "frontend" / "tests" / "parity.json"

EXTRA = [  # edge cases the fixtures don't cover
    "Ông NGUYỄN VĂN ANH (anh Anh) gọi 0912.345.678, email nva@ví-dụ.vn; CMND số 123456789, hộ chiếu B1234567.\n"
    "Chị Mai ở Hà Nội. Bà Trần Thị Mai, sinh ngày 01/02/1980, STK: 0123 4567 8901, MST 0101234567-001.\n"
    "Địa chỉ: số 5 ngõ 10 phố Huế, phường Ngọc Khánh, Hà Nội\r\nDòng cuối không xuống",
    "Không có gì nhạy cảm ở đây cả.",
]
RAWS = [
    '{"entities":[{"label":"Customer","text":"Nguyễn Văn A"},{"label":"Phone","text":"0912 345 678"}',
    '{"entities":[]}',
    "Customer: Nguyễn Văn A\n- Health: \"viêm gan B\"\nIncome: 12.000.000 đồng/tháng\n\nFoo: bar",
    "KHÔNG",
    "Xin lỗi, tôi không hiểu.",
    '{"label":"Email","text":"a\\u00e9@x.vn"}',
]


def ent(e):
    d = asdict(e)
    d["sources"] = list(d["sources"])
    return d


def ocr_cases():
    import make_fixtures as mf
    from PIL import Image
    imgs = {"scan": mf.scanned(mf.SCAN_CITIZEN), "tilt": mf.scanned(mf.SCAN_SECOND, angle=-4), "photo": mf.scanned(mf.SCAN_CITIZEN, 3, True),
            "turned": mf.scanned(mf.SCAN_SECOND).rotate(90, expand=True), "large": mf.scanned(mf.SCAN_SECOND, dpi=300)}
    out = []
    for name, img in imgs.items():
        text, conf = ocr.read(img)
        out.append({"name": name, "w": img.width, "h": img.height, "px": base64.b64encode(img.tobytes()).decode(),
                    "skew": ocr.skew(img), "text": text, "conf": conf})
    raw = ["O372 665 190", "O9I2.345.678, l", "CCCD 001 O90012 345.", "(O28 3822 1177)", "x(@y.vn", "Sĩ;2008;0§66709451;tay", "|0912345678|", "Đ10O0 (O28)", "B1234567 Il |", "0 0 1 0 9 0 0 1 2 3 4 5"]
    return {"images": out, "fix": [[r, ocr.fix(r)] for r in raw], "notes": ocr.notes([1, 2], [2], list(range(1, 30)))}


WORDS = ["Dự án Sao Mai", "sao mai", "ACME", "Hà Nội", "a+b (c)"]


def plausible_cases():
    texts = ["Bệnh nhân bị viêm gan B, điều trị tại Bệnh viện Bạch Mai.", "Turns AI models into working software; B.Eng., Robot and Artificial Intelligence.",
             "My doctor diagnosed type 2 diabetes. Salary 38,000,000 VND per month.", "Lương 21.300.000 đ/tháng, thu nhập hơn 20 triệu.", "Ông Trần Văn Tim ở Ho Chi Minh City, optimising models.",
             "Cô ấy MANG THAI tháng thứ 4.", "ĐAU lưng", "Gantt chart, organ donor list.", "CI/CD pipeline, Docker deployment."]
    items = [("Health", "viêm gan B"), ("Health", "AI models"), ("Health", "B.Eng"), ("Health", "type 2 diabetes"), ("Income", "38,000,000 VND per month"), ("Income", "hơn 20 triệu"),
             ("Income", "working software"), ("Health", "Tim"), ("Health", "tháng thứ 4"), ("Health", "lưng"), ("Health", "Gantt chart"), ("Health", "CI"), ("Health", "Docker deployment")]
    return [{"text": t, "label": lb, "value": v, "keep": bool(ai_llm.validate(t, 0, [(lb, v)]))} for t in texts for lb, v in items if v in t]


def words_cases():
    out = []
    for text, spans in [("dự án SAO MAI của ACME, gặp Sao Mai ở Hà Nội; a+b (c). ACMEX", []),
                        ("Ông Trần Sao Mai ở số 5 phố Huế, Hà Nội làm Dự án Sao Mai", [("Customer", "Trần Sao Mai"), ("Address", "số 5 phố Huế, Hà Nội"), ("Customer", "Sao Mai")])]:
        ents = [Entity(lb, v, text.rfind(v), text.rfind(v) + len(v), "ner", 0.9, ("ner",)) for lb, v in spans]
        out.append({"text": text, "ents": [ent(e) for e in ents], "out": [ent(e) for e in mask_words(text, ents, WORDS)]})
    return out


def main():
    ner = ai_ner.load(-1)
    docs = []
    for name, text, gold in load_fixtures() + load_fixtures(holdout=True) + [(f"extra{i}", t, []) for i, t in
                                                                             enumerate(EXTRA)]:
        ner_ents = ai_ner.detect(ner, text)
        items = [(g["label"], g["text"]) for g in gold] + [("Sensitive", "không tồn tại trong văn bản")]
        if len(gold) >= 2:  # a merged item, as small models produce: only its verbatim parts may count
            items.append(("Health", f"{gold[0]['text']}, {gold[1]['text']} và bịa đặt"))
        llm_ents = []
        for off, chunk in ai_llm.chunks(text):
            llm_ents += ai_llm.validate(chunk, off, items)
        cands = rules.detect(text, names=False) + ner_ents + llm_ents
        merged = pii.propagate(text, pii.merge([pii.strip_title(e) for e in cands]))
        final = pii.flag_disagreements(merged)

        vault = Vault()
        preview = copy.deepcopy(vault).mask(text, final)
        overrides = {"disabled": [final[0].id] if final else [], "added": [{"label": "Sensitive", "start": 0, "end": 5}]}
        reviewed = apply_overrides(text, final, overrides)
        masked = vault.mask(text, reviewed)
        msg = "Hỏi về " + " và ".join(e.text for e in final[:4]) + " nhé"
        known = vault.known_entities(msg)
        payload = {"system": assistant.SYSTEM_PROMPT,
                   "messages": [{"role": "user", "content": f"<tài liệu>\n{masked}\n</tài liệu>\n\n{msg}"}]}
        old = ai_llm.CHUNK_CHARS
        ai_llm.CHUNK_CHARS = 1200
        chunks_1200 = ai_llm.chunks(text)
        ai_llm.CHUNK_CHARS = 2400
        chunks_2400 = ai_llm.chunks(text)
        ai_llm.CHUNK_CHARS = old
        docs.append({
            "name": name, "text": text, "gold": items,
            "rules_names": [ent(e) for e in rules.detect(text, names=True)],
            "rules_nonames": [ent(e) for e in rules.detect(text, names=False)],
            "ner": [ent(e) for e in ner_ents],
            "llm": [ent(e) for e in llm_ents],
            "final": [ent(e) for e in final],
            "chunks_1200": chunks_1200, "chunks_2400": chunks_2400,
            "preview": preview, "overrides": overrides, "masked": masked,
            "msg": msg, "known": [ent(e) for e in known], "unmasked": vault.unmask(masked),
            "leaks_masked": vault.leaks(masked), "leaks_raw": vault.leaks(text),
            "echo": assistant.echo_reply(payload), "payload": payload,
        })
    parsed = [{"raw": r, "parsed": ai_llm.parse(r)} for r in RAWS]
    pdfs = []
    for f in sorted((ROOT / "backend" / "fixtures").glob("*.pdf")):
        try:
            pdfs.append({"file": f.name, "pages": extract_text(f.read_bytes())})
        except PdfError as e:
            pdfs.append({"file": f.name, "error": str(e)})
    files = []
    for f in sorted(f for ext in ("docx", "xlsx", "pptx", "csv", "txt", "zip") for f in (ROOT / "backend" / "fixtures").glob(f"*.{ext}")):
        try:
            files.append({"file": f.name, "pages": readers.extract(f.name, f.read_bytes())})
        except PdfError as e:
            files.append({"file": f.name, "error": str(e)})
    OUT.write_text(json.dumps({"docs": docs, "parse": parsed, "pdfs": pdfs, "files": files, "llm_prompt": LLM_PROMPT, "prompts": [[t, assistant.system_prompt([{"role": "user", "content": t}])] for t in ("Xin chào", "[Customer_1] là ai?", "[x] [A_b]")],
        "styles": [[lang, n, assistant.system_prompt([{"role": "user", "content": "a"}], lang, n)] for lang in ("vi", "en", "auto") for n in ("short", "detailed")], "words": words_cases(), "plausible": plausible_cases(), "ocr": ocr_cases()}, ensure_ascii=False, indent=1))
    print(f"wrote {OUT} ({len(docs)} docs)")


if __name__ == "__main__":
    main()
