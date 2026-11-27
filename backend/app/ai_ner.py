"""Vietnamese NER transformer (on-device): the primary detector for person names and addresses."""
import re

from transformers import pipeline

from app.entity import Entity

MODEL = "NlpHUST/ner-vietnamese-electra-base"
MAX_TOKENS = 400  # model limit is 512; leave room for special tokens (full contract = 958 tokens -> crash)

# A merged LOCATION run counts as a personal Address only if it is house-level, or several parts incl. a
# ward/commune. A street or a list of cities ("đường Trần Hưng Đạo", "Đà Nẵng, Cần Thơ") is not personal.
HOUSE_LEVEL = re.compile(r"\d|\b(số|ngõ|ngách|hẻm|kiệt|tổ|thôn|ấp|xóm|bản)\b", re.I)
WARD_LEVEL = re.compile(r"\b(phường|xã|thị trấn)\b", re.I)
LOC_JOIN = re.compile(r"^[ \t]*,?[ \t]*$")  # what may sit between two LOCATION spans of one address


def load(device: int = 0):
    return pipeline("token-classification", model=MODEL, aggregation_strategy="simple", device=device)


def raw(ner, text: str) -> list[dict]:
    """[{group, score, start, end, text}] with offsets into `text` (text must fit MAX_TOKENS)."""
    return [
        {"group": e["entity_group"], "score": float(e["score"]), "start": e["start"], "end": e["end"],
         "text": text[e["start"]:e["end"]]}
        for e in ner(text)
    ]


def chunks(tokenizer, text: str) -> list[tuple[int, str]]:
    """Split on line boundaries into (offset, chunk) pieces of at most MAX_TOKENS tokens."""
    out, start, cur = [], 0, ""
    pos = 0
    for line in text.splitlines(keepends=True):
        if cur and len(tokenizer(cur + line, add_special_tokens=False)["input_ids"]) > MAX_TOKENS:
            out.append((start, cur))
            start, cur = pos, ""
        if not cur and len(tokenizer(line, add_special_tokens=False)["input_ids"]) > MAX_TOKENS:
            # ponytail: a single line over the limit is split by characters; names cut at the seam may be missed
            for i in range(0, len(line), 800):
                out.append((pos + i, line[i:i + 800]))
            start = pos + len(line)
        else:
            cur += line
        pos += len(line)
    if cur:
        out.append((start, cur))
    return out


def detect(ner, text: str) -> list[Entity]:
    found: list[dict] = []
    for off, chunk in chunks(ner.tokenizer, text):
        for e in raw(ner, chunk):
            found.append({**e, "start": e["start"] + off, "end": e["end"] + off})

    ents: list[Entity] = []
    for e in found:
        span = text[e["start"]:e["end"]]
        if e["group"] == "PERSON" and len(span) >= 2 and span[0].isupper():
            ents.append(Entity("Customer", span, e["start"], e["end"], "ner", round(e["score"], 3)))

    # Merge adjacent LOCATION spans ("Số 12 ngõ 34 phố Kim Mã" + ", " + "phường Ngọc Khánh" + ...) into one run.
    runs: list[list[dict]] = []
    for e in sorted((e for e in found if e["group"] == "LOCATION"), key=lambda e: e["start"]):
        if runs and LOC_JOIN.match(text[runs[-1][-1]["end"]:e["start"]]):
            runs[-1].append(e)
        else:
            runs.append([e])
    for run in runs:
        s, t = run[0]["start"], run[-1]["end"]
        span = text[s:t]
        if HOUSE_LEVEL.search(span) or (len(run) >= 2 and WARD_LEVEL.search(span)):
            score = round(min(e["score"] for e in run), 3)
            ents.append(Entity("Address", span, s, t, "ner", score))
    return ents
