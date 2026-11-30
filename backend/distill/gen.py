"""Synthetic training documents for the small PII model: fake people -> Qwen3-4B (on this GPU) writes documents that must
quote their values verbatim -> the values found in the text are the labels, plus what Qwen3-4B and the NER agree on.
Output: data/distill/teacher.jsonl ({"type", "text", "gold": [[label, value], ...]}). All values are fake.

Run: .venv/bin/python backend/distill/gen.py [N]     (resumable: appends)
"""
import json
import random
import re
import sys
import time
import unicodedata
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app import ai_ner, pii, rules  # noqa: E402
from distill import vocab as v  # noqa: E402

OUT = ROOT / "data" / "distill" / "teacher.jsonl"
DOCS = """hợp đồng lao động;hợp đồng thuê nhà;hợp đồng mua bán xe máy cũ;hợp đồng vay tiền cá nhân;đơn xin nghỉ ốm;đơn xin nghỉ thai sản;đơn xin thôi việc;đơn xin trợ cấp khó khăn;đơn khiếu nại;đơn tố cáo;
đơn ly hôn thuận tình;đơn xin miễn giảm học phí;đơn xin xác nhận tạm trú;bệnh án tóm tắt;giấy ra viện;phiếu kết quả xét nghiệm;đơn thuốc;phiếu khám sức khỏe định kỳ;giấy chuyển tuyến;phiếu tư vấn tâm lý;
email công việc gửi phòng nhân sự;email gửi ngân hàng;tin nhắn trao đổi giữa hai đồng nghiệp;biên bản họp;biên bản tai nạn lao động;biên bản hòa giải;biên bản bàn giao;phiếu lương;quyết định bổ nhiệm;quyết định điều chuyển;
quyết định kỷ luật;hồ sơ vay vốn ngân hàng;tờ trình thẩm định tín dụng;hồ sơ yêu cầu bồi thường bảo hiểm;giấy yêu cầu bảo hiểm nhân thọ;sơ yếu lý lịch;CV xin việc;thư giới thiệu ứng viên;phiếu đánh giá nhân viên;
ghi chú cuộc gọi chăm sóc khách hàng;phiếu tiếp nhận khách hàng;giấy ủy quyền;di chúc;giấy khai sinh (trích lục);lý lịch học sinh;nhận xét của giáo viên chủ nhiệm về học sinh;báo cáo của nhân viên công tác xã hội;
danh sách hộ nghèo kèm hoàn cảnh;nhật ký điều dưỡng;báo cáo ca bệnh;thư xin hoãn trả nợ;giấy đề nghị tạm ứng;ủy nhiệm chi;bản tường trình;bản tự khai;hồ sơ xin cấp thẻ;phiếu đăng ký khám bệnh;hồ sơ hưởng trợ cấp thất nghiệp;
bài viết kêu gọi quyên góp cho một hoàn cảnh;bản tin nội bộ chúc mừng nhân viên;hồ sơ tuyển dụng kèm ghi chú phỏng vấn;kê khai thu nhập và tài sản;thông báo nợ quá hạn;bản án dân sự (trích);hợp đồng dịch vụ giúp việc gia đình""".replace("\n", "").split(";")
NEG = """báo cáo kết quả kinh doanh quý;thông báo lịch nghỉ lễ của công ty;chính sách bảo hiểm sức khỏe chung;bài báo phổ biến kiến thức về bệnh tiểu đường;hướng dẫn phòng chống sốt xuất huyết;tin tuyển dụng (có khoảng lương);
quy trình vận hành máy móc;điều khoản sử dụng dịch vụ;quy chế lương thưởng của công ty (mức chung);nghị quyết đại hội cổ đông không nêu tên cá nhân;thông cáo báo chí của doanh nghiệp;bài giới thiệu du lịch một tỉnh;hợp đồng khung giữa hai công ty (không nêu người đại diện);
báo cáo thống kê y tế của tỉnh;biểu phí dịch vụ ngân hàng;giới thiệu bệnh viện;hướng dẫn cài đặt phần mềm;kế hoạch đào tạo;biên bản nghiệm thu công trình không nêu tên người;nội quy lao động;báo cáo tài chính tóm tắt;bài phân tích thị trường bất động sản""".replace("\n", "").split(";")
STYLES = ["trang trọng, có các điều khoản đánh số", "dạng biểu mẫu, mỗi dòng một trường 'Nhãn: giá trị'", "dạng đoạn văn liền mạch", "ngắn gọn, gạch đầu dòng", "thân mật, đời thường", "hành chính, có quốc hiệu tiêu ngữ",
          "kể chuyện, thông tin nằm rải rác trong câu", "có bảng dạng cột phân cách bằng ký tự |", "viết hơi ẩu, câu cụt, viết tắt thông dụng"]
FIELDS = {"DateOfBirth": ("ngày sinh", v.dob, .45), "IdentityNumber": ("số giấy tờ", v.idnum, .4), "Phone": ("điện thoại", v.phone, .4), "BankAccount": ("số tài khoản", v.bank, .18),
          "TaxCode": ("mã số thuế", lambda r: v.digits(r, 10), .12), "Address": ("địa chỉ", v.address, .45), "Income": ("lương/thu nhập", v.money, .5), "Health": ("sức khỏe", None, .6)}


def scenario(r: random.Random) -> dict:
    if r.random() < .18:
        kind = r.choice(NEG)
        return {"type": kind, "neg": True, "values": [], "people": [], "prompt":
                f"Viết {kind} bằng tiếng Việt, văn phong {r.choice(STYLES)}, khoảng {r.choice([80, 150, 250, 350])} từ. Có thể nhắc tên công ty, ngân hàng, bệnh viện, địa danh, số tiền kinh doanh, số hóa đơn. "
                "TUYỆT ĐỐI không nêu tên riêng, số điện thoại hay thông tin của bất kỳ cá nhân nào. Chỉ trả về nội dung văn bản, không markdown, không lời dẫn."}
    kind = r.choice(DOCS)
    people = [v.person(r) for _ in range(r.choice([1, 1, 1, 2, 2, 3, 4]))]
    values, lines = [], []
    for i, p in enumerate(people):
        sub = [f'họ tên "{p["shown"]}"']
        values.append(["Customer", p["shown"]])
        for label, (vn, fn, prob) in FIELDS.items():
            if i and label in ("BankAccount", "TaxCode", "Address"): prob *= .5
            if r.random() > prob: continue
            if label == "Health":
                for h in r.sample(v.HEALTH, r.choice([1, 1, 1, 2, 2, 3])):
                    values.append(["Health", h]); sub.append(f'sức khỏe "{h}"')
            else:
                x = fn(r); values.append([label, x]); sub.append(f'{vn} "{x}"')
        if r.random() < .3:
            e = v.email(r, p["name"]); values.append(["Email", e]); sub.append(f'email "{e}"')
        if r.random() < .4: sub.append(f'nghề nghiệp {r.choice(v.JOBS)}')
        if r.random() < .55: sub.append(f'có lúc được gọi tắt là "{p["title"]} {p["given"]}"')
        lines.append(f"- Người {i + 1} ({'nam' if p['male'] else 'nữ'}): " + "; ".join(sub))
    extra = f"Có thể nhắc tới {r.choice(v.COMPANY)} và {r.choice(v.HOSP)}. " if r.random() < .6 else ""
    if r.random() < .35: extra += f"Có thể nêu thêm một số tiền không phải lương (ví dụ giá trị hợp đồng {r.randint(2, 900)}.000.000 đồng) và một ngày ký không phải ngày sinh. "
    return {"type": kind, "neg": False, "values": values, "people": [[p["name"], p["given"]] for p in people], "prompt":
            f"Viết {kind} bằng tiếng Việt, văn phong {r.choice(STYLES)}, khoảng {r.choice([60, 120, 200, 300, 400])} từ. Dùng NGUYÊN VĂN từng ký tự mọi giá trị trong ngoặc kép dưới đây "
            "(không in dấu ngoặc kép), không đổi cách viết, không thêm tên người hay bệnh nào khác. Viết như văn bản thật ngoài đời, câu chữ tự nhiên và đầy đủ, "
            "bệnh và thu nhập được kể trong ngữ cảnh; KHÔNG chép lại danh sách dưới đây, không dùng các chữ 'Người 1', 'được gọi tắt là':\n" + "\n".join(lines) + f"\n{extra}Chỉ trả về nội dung văn bản, không markdown, không lời dẫn."}


def nickname_rx(given): return re.compile(rf"\b(?:{pii.TITLES}|Anh|Chị|Ông|Bà|Em|Cô|Chú|Bác|Cậu|Dì)\s+{re.escape(given)}\b")


def gold_of(s: dict, text: str, llm_items: list, ner_ents: list) -> list:
    gold = {}
    def add(label, value):
        if len(value) >= 2 and value in text: gold.setdefault(value, label)
    for label, x in s["values"]:
        add(label, x)
        if label == "Customer":
            for alt in (x.upper(), x.title()): add(label, alt)
    for name, given in s["people"]:
        add("Customer", name)
        for m in nickname_rx(given).finditer(text): add("Customer", m.group(0))
    covered = lambda x: any(x in g or g in x for g in gold)
    ner_names = {e.text.lower() for e in ner_ents if e.label == "Customer"}
    for label, x in llm_items:
        x = x.strip()
        if x not in text or covered(x) or len(x) < 2: continue
        if label == "Customer" and any(x.lower() in n or n in x.lower() for n in ner_names): add(label, x)
        elif s["neg"]: continue
        elif label == "Health" and len(x) <= 60: add(label, x)
        elif label == "Income" and re.search(r"\d", x) and len(x) <= 45: add(label, x)
        elif label in ("Phone", "Email", "IdentityNumber", "BankAccount", "TaxCode") and re.search(r"\d|@", x): add(label, x)
        elif label == "Address" and any(e.label == "Address" and (e.text in x or x in e.text) for e in ner_ents): add(label, x)
    for e in ner_ents:  # a name only the NER saw still has to be found
        if e.label == "Customer" and e.score > .95 and len(e.text.split()) >= 2 and not covered(e.text) and not s["neg"]: add("Customer", e.text)
    return sorted(([lb, x] for x, lb in gold.items()), key=lambda g: text.find(g[1]))


def main():
    from distill.batch_llm import BatchLLM  # before anything that loads torch's CUDA
    from app import ai_llm
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3200
    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = sum(1 for _ in open(OUT)) if OUT.exists() else 0
    r, ner = random.Random(20261130 + done), ai_ner.load(-1)
    from huggingface_hub import hf_hub_download
    llm = BatchLLM(hf_hub_download(ai_llm.PROFILES["fast"]["GGUF_REPO"], ai_llm.PROFILES["fast"]["GGUF_FILE"]), n_seq=20)
    chat = lambda *m: "".join(f"<|im_start|>{role}\n{c}<|im_end|>\n" for role, c in m) + "<|im_start|>assistant\n"
    extract, left, made, t0 = deque(), n - done, 0, time.time()

    def next_job():
        nonlocal left
        if extract: return extract.popleft()
        if left <= 0: return None
        left -= 1
        s = scenario(r)
        return ("write", s), chat(("user", s["prompt"])), 700, .9

    with open(OUT, "a", encoding="utf-8") as f:
        for (kind, *a), out in llm.run(next_job):
            if kind == "write":
                t = re.sub(r"\*\*|^#+ ", "", unicodedata.normalize("NFC", out).strip(), flags=re.M)[:2300]
                if len(t) >= 60: extract.append((("extract", a[0], t), chat(("system", ai_llm.SYSTEM_PROMPT_LINES), ("user", t)), 400, 0))
                continue
            s, t = a
            gold = gold_of(s, t, ai_llm.parse(out) or [], ai_ner.detect(ner, t))
            f.write(json.dumps({"type": s["type"], "neg": s["neg"], "want": len(s["values"]), "text": t, "gold": gold}, ensure_ascii=False) + "\n"); f.flush()
            made += 1
            if made % 20 == 0: print(f"{done + made}/{n}  {made / (time.time() - t0) * 60:.0f} docs/min", flush=True)


if __name__ == "__main__":
    main()
