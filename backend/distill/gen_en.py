"""Synthetic English and mixed Vietnamese-English documents for the small PII model, the same way as gen.py: fake people -> Qwen3-4B (on
this GPU) writes a document that must quote their values verbatim -> the values found in the text are the labels.

Why: the first model was trained on Vietnamese only, and on an English CV it looped and called skills and degrees "Health". Half of
these documents are CVs, job posts, technical notes and reports where "model", "health check" or "income statement" are NOT personal
data; the rest carry real English health and income details. Labels: the planted values, what the rules find (phone, email, ID), and
"Mr./Ms. <name>" short forms. The teacher's own guesses are not used, so a word the writer was not asked for is never a label.
Output: data/distill/teacher_en.jsonl. All values are fake. Run: .venv/bin/python backend/distill/gen_en.py [N]   (resumable)
"""
import json
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app import ai_llm, rules  # noqa: E402
from distill import vocab as v  # noqa: E402

OUT = ROOT / "data" / "distill" / "teacher_en.jsonl"
# kind -> (health probability, income probability): a CV almost never states an illness
DOCS = {"resume of a software engineer": (0, .15), "resume of an AI / machine learning intern": (0, .1), "resume of a data analyst": (0, .15), "resume of an accountant": (0, .2),
        "resume of a nurse": (0, .1), "resume of a marketing executive": (0, .2), "LinkedIn profile summary": (0, 0), "cover letter for a job application": (0, .25),
        "reference letter for a former employee": (0, .1), "job offer letter": (0, .9), "employment contract": (.05, .9), "payslip": (0, 1), "annual performance review": (.1, .5),
        "email to HR asking for sick leave": (1, .4), "email to a manager about a medical appointment": (1, 0), "medical certificate": (1, 0), "hospital discharge summary": (1, 0),
        "insurance claim form": (.9, .6), "health insurance application": (.9, .5), "bank loan application": (.3, 1), "credit assessment memo": (.2, 1), "tenancy agreement": (0, .4),
        "meeting minutes that mention colleagues": (.1, .1), "customer support ticket": (.2, 0), "chat between two colleagues": (.4, .3), "visa application form": (.2, .6),
        "scholarship application": (.2, .4), "incident report at a factory": (.6, 0), "letter to a school about a student's condition": (1, 0)}
NEG = ["job posting with a salary range and no names", "technical design document for a web service, mentioning health checks, models and deployments",
       "README of an open-source machine learning project", "release notes of a mobile app", "quarterly financial report with an income statement, revenue and profit",
       "research paper abstract about a computer vision model", "abstract of a medical study on a public dataset, without patient details", "general terms of a health insurance policy",
       "hospital services and opening hours page", "university course syllabus for machine learning", "API documentation of a payment gateway", "blog post about diabetes awareness for the public",
       "product specification of an IoT device", "internal guideline on code review", "company announcement about a new office", "lesson plan for an English class",
       "description of an AI model card: training data, evaluation metrics, limitations", "data science interview questions", "monthly sales dashboard summary", "cloud cost optimisation report"]
MIXED = ["CV song ngữ Việt - Anh của một lập trình viên", "email công việc của nhóm kỹ thuật pha nhiều từ tiếng Anh", "báo cáo dự án AI bằng tiếng Việt có thuật ngữ tiếng Anh (model, deploy, health check, pipeline)",
         "tin nhắn Slack giữa hai đồng nghiệp ở công ty công nghệ, trộn tiếng Anh", "đơn xin nghỉ ốm của nhân viên công ty nước ngoài, viết nửa Việt nửa Anh", "hồ sơ ứng tuyển thực tập sinh AI viết bằng tiếng Việt kèm mục Skills tiếng Anh"]
STYLES = ["formal", "a form with one 'Field: value' per line", "plain paragraphs", "short bullet points", "casual", "a table with | between columns", "terse, with abbreviations",
          "the layout of text copied out of a PDF, with lines broken in the middle of sentences"]
HEALTH_EN = """type 2 diabetes; high blood pressure; asthma; chronic kidney disease stage 3; breast cancer stage 2; lung cancer; thyroid cancer; hepatitis B; hepatitis C; HIV positive; tuberculosis;
major depressive disorder; generalized anxiety disorder; bipolar disorder; schizophrenia; ADHD; autism spectrum disorder; insomnia; migraine; epilepsy; Parkinson's disease; early-onset Alzheimer's;
a stroke last year; coronary artery disease; heart failure; atrial fibrillation; a pacemaker; a fractured left wrist; a broken leg; a torn ACL; a herniated disc at L4-L5; chronic back pain; rheumatoid arthritis;
gout; osteoporosis; lupus; psoriasis; severe eczema; peanut allergy; penicillin allergy; celiac disease; Crohn's disease; ulcerative colitis; gastric ulcer; gallstones; appendicitis; pneumonia; long COVID;
dengue fever; pregnancy at 20 weeks; a high-risk pregnancy; postpartum depression; endometriosis; polycystic ovary syndrome; infertility treatment; hearing loss in the right ear; glaucoma; cataracts;
partial blindness; a mobility impairment; uses a wheelchair; alcohol dependence; in recovery from opioid addiction; obesity; anemia; thalassemia; hemophilia; leukemia; chemotherapy; dialysis three times a week;
a kidney transplant; open-heart surgery; concussion; burns on both arms; post-traumatic stress disorder; panic attacks; chronic fatigue syndrome; sleep apnea""".replace("\n", " ")
HEALTH_EN = [h.strip() for h in HEALTH_EN.split(";") if h.strip()]
VI_ONLY = SENSITIVE_ONLY = False
COMMON = set("the and van long man son tam ten thu may nam hoa lam hai an my linh ha".split())  # also English words, or too short to be sure
# Vietnamese symptoms as case reports and people tell them: the first model knew disease names but missed most of these (PhoNER_COVID19)
SYMPTOMS = """ho; ho khan; ho có đờm; đờm nhiều; sốt; sốt cao; sốt nhẹ; sốt kéo dài; ớn lạnh; rét run; đau họng; rát họng; khàn tiếng; sổ mũi; chảy nước mũi; nghẹt mũi; khó thở; khó thở nhẹ; thở nhanh;
tức ngực; đau ngực; mệt mỏi; mệt lả; cơ thể mệt mỏi; đau đầu; nhức đầu; chóng mặt; đau mỏi cơ; đau nhức toàn thân; đau nhức xương khớp; mất vị giác; mất khứu giác; buồn nôn; nôn; nôn ói; tiêu chảy;
đau bụng; chán ăn; sụt cân; phát ban; nổi mẩn đỏ; ngứa; phù chân; vàng da; tím tái; đầu chi tím; lơ mơ; hôn mê; co giật; ngất; tụt huyết áp; nhịp tim nhanh; suy hô hấp; viêm phổi; viêm phổi nặng; tổn thương phổi;
khò khè; tiểu ít; xuất huyết dưới da; chảy máu cam; đau mắt đỏ; mờ mắt; ù tai; mất ngủ; hay quên; run tay; tê bì chân tay; yếu nửa người; méo miệng; nói khó; đau lưng; đau thắt lưng; đi tiểu buốt""".replace("\n", " ")
SYMPTOMS = [x.strip() for x in SYMPTOMS.split(";") if x.strip()]
# mental health, disability, implants, procedures: what the symptom list lacks (none of these is a phrase from evalset.py)
SENSITIVE = """ý định tự sát; hành vi tự hại; từng cố tự sát; rối loạn lưỡng cực; tâm thần phân liệt; rối loạn hoảng sợ; rối loạn stress sau sang chấn;
rối loạn ám ảnh cưỡng chế; tăng động giảm chú ý; tự kỷ; nghiện ma túy đá; đang cai nghiện bằng methadone; hoang tưởng bị hại; ảo giác thính giác; chán ăn tâm thần;
khiếm thị; khuyết tật trí tuệ; câm điếc bẩm sinh; liệt hai chân; cụt chân phải; mất 61% sức lao động; thương binh hạng 2/4; bại não; hội chứng Down; điếc tai phải;
đặt stent mạch vành; ghép thận; thay khớp háng; mổ bắc cầu động mạch vành; cấy ốc tai điện tử; chạy thận nhân tạo; nạo phá thai; đang điều trị ARV; nhiễm HIV;
giang mai; động kinh; Alzheimer giai đoạn đầu; Parkinson; đột quỵ cũ""".replace("\n", " ")
SENSITIVE = [x.strip() for x in SENSITIVE.split(";") if x.strip()]
SENSITIVE_KINDS = ["phiếu tham vấn tâm lý", "hồ sơ đề nghị trợ cấp khuyết tật", "giấy chuyển viện", "tờ khai bệnh sử khi mua bảo hiểm nhân thọ", "biên bản giám định y khoa",
                   "tin nhắn tâm sự với bạn thân về người nhà", "báo cáo của nhân viên công tác xã hội", "đơn xin miễn giảm học phí của sinh viên", "ghi chú bàn giao của bác sĩ tâm thần"]
KNOWN_ILLNESS = sorted({x for x in SYMPTOMS + SENSITIVE + HEALTH_EN + v.HEALTH if len(x) >= 3}, key=len, reverse=True)
VI_CASE = ["bản tin về một ca bệnh truyền nhiễm, kể triệu chứng và lịch trình của bệnh nhân", "báo cáo dịch tễ của trạm y tế về một bệnh nhân", "tin nhắn kể với bạn về bệnh của người thân",
           "phiếu khám bệnh ghi triệu chứng", "nhật ký điều trị của điều dưỡng", "bài đăng mạng xã hội hỏi về triệu chứng của con", "email xin nghỉ học vì ốm gửi giáo viên chủ nhiệm",
           "biên bản bàn giao bệnh nhân giữa hai ca trực"]
MONTHS = "January February March April May June July August September October November December".split()


def name_en(r, p):
    """Vietnamese names as English documents write them: with or without accents, often given name first; now and then a foreign name."""
    if r.random() < .15:
        first = r.choice("Daniel Emily James Sarah Michael Olivia David Sophie Kenji Mei Arjun Priya Lucas Anna Thomas Hana".split())
        return f"{first} {r.choice('Carter Nguyen Tanaka Wong Patel Schmidt Kim Lee Martin Brown Garcia Tran'.split())}", first
    n = p["name"] if r.random() < .5 else " ".join(w.capitalize() for w in v.noaccent(p["name"]).split())
    parts = n.split()
    if r.random() < .35: n = " ".join(parts[1:] + parts[:1])  # Minh Anh Nguyen
    return (n.upper() if r.random() < .15 else n), (parts[-1] if not n.endswith(parts[0]) else parts[-1])


def dob_en(r):
    d, m, y = r.randint(1, 28), r.randint(1, 12), r.randint(1960, 2006)
    return r.choice([f"{d:02}/{m:02}/{y}", f"{d} {MONTHS[m - 1]} {y}", f"{MONTHS[m - 1]} {d}, {y}", f"{y}-{m:02}-{d:02}", f"{d:02}.{m:02}.{y}"])


def address_en(r):
    num = r.randint(1, 480)
    street = v.noaccent(r.choice(v.STREET)).title() if r.random() < .6 else r.choice(v.STREET)
    city = r.choice(["Ho Chi Minh City", "Hanoi", "Da Nang", "Hai Phong", "Can Tho", "Thu Duc City", "Bien Hoa", "Nha Trang"])
    return r.choice([f"{num} {street} Street, District {r.randint(1, 12)}, {city}", f"Apartment {r.randint(2, 30)}{r.randint(1, 20):02}, {num} {street}, {city}",
                     f"No. {num}, {street} St., {v.noaccent(r.choice(v.WARD)).title()} Ward, {city}", f"{num} {street}, {city}, Vietnam"])


def money_en(r):
    n = r.randint(8, 90)
    return r.choice([f"{n},000,000 VND per month", f"{n},000,000 VND/month", f"VND {n},500,000 a month", f"{n} million VND per month", f"${r.randint(8, 60) * 100} per month",
                     f"USD {r.randint(18, 90)},000 a year", f"${r.randint(20, 120)},000 per year", f"a gross salary of {n} million VND", f"{n} million dong net per month", f"${r.randint(12, 45)}/hour"])


FIELDS = {"DateOfBirth": ("date of birth", dob_en, .35), "IdentityNumber": ("ID or passport number", v.idnum, .3), "Phone": ("phone", v.phone, .65), "Email": ("email", None, .6),
          "Address": ("home address", address_en, .35), "BankAccount": ("bank account", v.bank, .12)}


def initials(p) -> str:
    """N.V.A, as the news writes a patient's name."""
    return ".".join(w[0] for w in p["name"].split()).upper()


def vi_case(r: random.Random) -> dict:
    p = v.person(r)
    who = r.choice([p["shown"], p["shown"], initials(p), f'{p["title"]} {p["given"]}'])
    if SENSITIVE_ONLY:
        kind, symptoms = r.choice(SENSITIVE_KINDS), r.sample(SENSITIVE, r.choice([1, 2, 2, 3])) + r.sample(SYMPTOMS, r.choice([0, 0, 1, 2]))
    else:
        kind, symptoms = r.choice(VI_CASE), r.sample(SYMPTOMS, r.choice([2, 3, 3, 4, 5]))
    values = [["Customer", who]] + [["Health", x] for x in symptoms]
    sub = [f'tên "{who}"'] + [f'tình trạng sức khỏe "{x}"' for x in symptoms]
    if r.random() < .3:
        x = v.phone(r); values.append(["Phone", x]); sub.append(f'điện thoại "{x}"')
    return {"kind": kind, "neg": False, "values": values, "short": [], "prompt":
            f"Viết {kind} bằng tiếng Việt, khoảng {r.choice([80, 140, 220, 300])} từ. Dùng NGUYÊN VĂN từng ký tự mọi giá trị trong ngoặc kép (không in dấu ngoặc kép), "
            "không thêm tên người, số điện thoại hay triệu chứng, bệnh, tình trạng sức khỏe nào khác. Có thể nêu tuổi, giới tính, nơi ở chung chung (tỉnh, huyện), ngày giờ, tên bệnh viện. "
            "Không chép lại danh sách:\n- " + "; ".join(sub) + "\nChỉ trả về nội dung văn bản, không markdown, không lời dẫn."}


def scenario(r: random.Random) -> dict:
    if VI_ONLY:
        return vi_case(r)
    k = r.random()
    if k < .12:
        kind = r.choice(NEG)
        return {"kind": kind, "neg": True, "values": [], "short": [], "prompt":
                f"Write a {kind} in English, style: {r.choice(STYLES)}, about {r.choice([90, 160, 250, 350])} words. It may name companies, products, cities and amounts of money, "
                "but must NOT name any individual person or give anyone's phone, email or personal details. Return only the text, no markdown, no preamble."}
    mixed = k > .85
    kind = r.choice(MIXED) if mixed else r.choice(list(DOCS))
    ph, pi = (.5, .5) if mixed else DOCS[kind]
    people = [v.person(r) for _ in range(r.choice([1, 1, 1, 2, 2, 3]))]
    values, short, lines = [], [], []
    for i, p in enumerate(people):
        shown, given = (p["shown"], p["given"]) if mixed else name_en(r, p)
        values.append(["Customer", shown])
        short.append(given)
        sub = [f'name "{shown}"']
        for label, (word, fn, prob) in FIELDS.items():
            if i and label in ("BankAccount", "Address", "IdentityNumber"): prob *= .4
            if r.random() > prob: continue
            x = v.email(r, p["name"]) if label == "Email" else fn(r)
            values.append([label, x]); sub.append(f'{word} "{x}"')
        if r.random() < ph:
            for h in r.sample(v.HEALTH if mixed else HEALTH_EN, r.choice([1, 1, 2])):
                values.append(["Health", h]); sub.append(f'health condition "{h}"')
        if r.random() < pi and i == 0:
            x = v.money(r) if mixed else money_en(r); values.append(["Income", x]); sub.append(f'salary or income "{x}"')
        lines.append(f"- Person {i + 1}: " + "; ".join(sub))
    lang = "trộn tiếng Việt và tiếng Anh như dân văn phòng công nghệ hay viết" if mixed else "English"
    return {"kind": kind, "neg": False, "values": values, "short": short, "prompt":
            f"Write a {kind} in {lang}, style: {r.choice(STYLES)}, about {r.choice([80, 150, 220, 320, 400])} words. Use EVERY value in quotes below EXACTLY as written, character for "
            "character (without the quotes); do not add any other person, phone number, email, illness or salary. Health conditions and money must appear in a natural context. "
            "Do not invent any other named person: a doctor, manager or colleague is mentioned by role only. "
            "Skills, tools, degrees, companies, projects and technical words are fine and should look realistic. Do NOT copy the list or write 'Person 1':\n"
            + "\n".join(lines) + "\nReturn only the text, no markdown, no preamble."}


def variants(name: str) -> set:
    """A name as a writer may turn it: the order of its words, accents, case."""
    out = set()
    for n in (name, " ".join(w.capitalize() for w in v.noaccent(name).split())):
        w = n.split()
        for x in (n, " ".join(w[1:] + w[:1]), " ".join(w[-1:] + w[:-1])):
            out |= {x, x.upper(), x.title()}
    return out


def usable(s: dict, text: str) -> bool:
    """Drop a document that would teach the model to leave something unmasked: a planted name, illness or income that is not there
    word for word (the writer translated or reworded it), a copy of the instructions, or a person who was not planted."""
    if re.search(r'(?:name|condition|salary or income|phone|email) "', text) or "Person 1" in text or len(re.findall(r':\s*"', text)) >= 3:
        return False
    for label, x in s["values"]:
        if label == "Customer" and not any(n in text for n in variants(x)): return False
        if label in ("Health", "Income") and x not in text: return False
    planted = {label for label, _ in s["values"]}
    if not s["neg"]:  # an illness or a salary the writer added on its own would have no label
        # a CV may well describe a healthcare project; there only a personal illness counts
        personal = re.compile(r"(?i)\b(?:diagnos\w*|suffer\w*|sick leave|my (?:illness|condition|disease|treatment))\b")
        if "Health" not in planted and (personal if DOCS.get(s["kind"], (1,))[0] == 0 else ai_llm.MEDICAL).search(text): return False
        if "Income" not in planted and re.search(r"(?i)\b(?:salary|wages?|income|earns?|earning|paid|per month|a month|per year|lương|thu nhập)\b|/month|/year", text): return False
        given = {x for label, x in s["values"] if label == "Health"}
        for term in KNOWN_ILLNESS:  # one the writer added on its own
            if term not in given and not any(term in g for g in given) and re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.I): return False
    known = " ".join(n for label, x in s["values"] if label == "Customer" for n in variants(x)).lower()
    for m in re.finditer(r"\b(?:Dr|Mr|Mrs|Ms|Prof)\.?\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", text):
        if m.group(1).lower() not in known: return False
    return True


def gold_of(s: dict, text: str) -> list:
    gold = {}
    def add(label, value):
        if len(value) >= 2 and value in text: gold.setdefault(value, label)
    for label, x in s["values"]:
        add(label, x)
        if label == "Customer":
            for n in variants(x): add(label, n)
    for given in s["short"]:  # "Mr. Anh", "Ms Nguyen", "chị Lan"
        for m in re.finditer(rf"(?<!\w)(?:Mr|Mrs|Ms|Miss|Dr|anh|chị|em|bạn|ông|bà)\.?\s+{re.escape(given)}(?!\w)", text, re.I):
            add("Customer", m.group(0))
    # English refers to people by one of their names alone: "Daniel has five years of...", "Nguyen led the team"
    taken = [(m.start(), m.end()) for x in gold for m in re.finditer(re.escape(x), text)]
    for label, x in s["values"]:
        if label != "Customer": continue
        ends = x.split()[:1] + x.split()[-1:]  # surname and given name; a middle name ("Thế", "Văn" = "The", "Van") is not a name alone
        for word in {w for e in ends for w in (e, v.noaccent(e).capitalize(), e.capitalize()) if len(w) >= 3 and w.lower() not in COMMON}:
            for m in re.finditer(rf"(?<![\w.]){re.escape(word)}(?!\w)", text):
                if not any(a <= m.start() < b for a, b in taken): add("Customer", word)
    if not s["neg"]:
        for e in rules.detect(text, names=False):
            if e.label in ("Phone", "Email", "IdentityNumber", "BankAccount", "TaxCode"): add(e.label, e.text)
    return sorted(([lb, x] for x, lb in gold.items()), key=lambda g: text.find(g[1]))


def recheck():
    """Apply the illness check to documents written before it existed: drop one that names a known illness it has no label for."""
    rows = [json.loads(line) for line in open(OUT, encoding="utf-8")]
    keep = []
    for d in rows:
        labelled = [x for lb, x in d["gold"] if lb == "Health"]
        extra = [t for t in KNOWN_ILLNESS if not any(t in x for x in labelled) and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", d["text"], re.I)]
        if d["neg"] or not extra: keep.append(d)
    OUT.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in keep), encoding="utf-8")
    print(f"recheck: kept {len(keep)} of {len(rows)}")


def main():
    if sys.argv[1:2] == ["recheck"]:
        return recheck()
    from distill.batch_llm import BatchLLM
    from huggingface_hub import hf_hub_download
    from app import ai_llm
    global VI_ONLY, SENSITIVE_ONLY
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    SENSITIVE_ONLY = "vi-sensitive" in sys.argv[2:]  # mental health, disability, implants
    VI_ONLY = SENSITIVE_ONLY or "vi-case" in sys.argv[2:]  # gen_en.py 2200 vi-case: add Vietnamese symptom documents up to 2200 in all
    done = sum(1 for _ in open(OUT)) if OUT.exists() else 0
    r = random.Random(20261203 + done)
    llm = BatchLLM(hf_hub_download(ai_llm.PROFILES["fast"]["GGUF_REPO"], ai_llm.PROFILES["fast"]["GGUF_FILE"]), n_seq=20)
    chat = lambda c: f"<|im_start|>user\n{c}<|im_end|>\n<|im_start|>assistant\n"
    left, made, skipped, t0 = n - done, 0, 0, time.time()

    def next_job():
        nonlocal left
        if made + done >= n: return None
        s = scenario(r)
        return ("write", s), chat(s["prompt"]), 700, .9

    with open(OUT, "a", encoding="utf-8") as f:
        for (_, s), out in llm.run(next_job):
            t = re.sub(r"\*\*|^#+ ", "", unicodedata.normalize("NFC", out).strip(), flags=re.M)[:2300]
            if len(t) < 60 or not usable(s, t):
                skipped += 1
                continue
            gold = gold_of(s, t)
            f.write(json.dumps({"type": s["kind"], "neg": s["neg"], "want": len(s["values"]), "text": t, "gold": gold}, ensure_ascii=False) + "\n"); f.flush()
            made += 1
            if made % 20 == 0: print(f"{done + made} kept, {skipped} dropped, {made / (time.time() - t0) * 60:.0f} docs/min", flush=True)


if __name__ == "__main__":
    main()
