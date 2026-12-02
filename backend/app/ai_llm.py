"""Local LLM (on-device): the contextual layer. Finds what only understanding reveals (health, income,
roles), validated so it can never invent text. Runs on the GPU; nothing leaves the machine."""
import json
import logging
import re
import threading
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from app import config
from app.entity import LABELS, Entity

log = logging.getLogger("veilguard.llm")

MODEL = "Qwen/Qwen3-4B-Instruct-2507"
CHUNK_CHARS = 1200
BATCH = 4
MAX_NEW_TOKENS = 700
# torch.compile(dynamic=True) on the forward pass: -12% on the contract (3.88s → 3.43s, identical output) but the
# first compile takes ~4.5 min, so it is opt-in (long-running servers only).
COMPILE = False
# Prompt-lookup decoding: extraction output is mostly copied from the input, so draft tokens are taken from
# matching n-grams in the prompt and verified in one forward pass (same greedy result, fewer steps).
# 0 = off (batched generation). Only works with batch size 1, so chunks then run one after another.
PROMPT_LOOKUP = 0
LOOKUP_NGRAM = 3

# Prompt v5: best of 5 variants on the fixtures (docs/step-3-ai-llm-context.md has the comparison).
# Examples use generic values, not fixture data, to avoid tuning to the test set.
SYSTEM_PROMPT = """Bạn là bộ lọc dữ liệu nhạy cảm (PII) cho văn bản tiếng Việt. Đọc từng dòng và liệt kê MỌI thông tin nhạy cảm (tên người, ngày sinh, số giấy tờ, SĐT, email, tài khoản, mã số thuế, địa chỉ, bệnh, thu nhập), kể cả người thứ hai, thứ ba và mọi lần xuất hiện. Trả về DUY NHẤT một JSON:
{"entities":[{"label":..., "text":...}]}
label thuộc:
- Customer: tên người (cả bên ký, người bảo lãnh, cán bộ, người quản lý) và tên gọi tắt như "anh Tuấn", "chị Mai"
- IdentityNumber: số CCCD/CMND/hộ chiếu · Phone · Email · BankAccount: số tài khoản · TaxCode: chỉ phần số của mã số thuế
- Address: địa chỉ cụ thể của một cá nhân (không phải tỉnh/thành đứng riêng, không phải địa chỉ cửa hàng/công ty)
- DateOfBirth: ngày sinh của một người, chép phần ngày (ví dụ "05/09/1979")
- Health: tên bệnh hoặc tình trạng sức khỏe, chép ngắn gọn (ví dụ "đái tháo đường")
- Income: số tiền lương/thu nhập của một cá nhân, chép kèm đơn vị (ví dụ "12.000.000 đồng/tháng")
"text" phải được chép NGUYÊN VĂN từ văn bản. Không đưa tên công ty, ngân hàng, bệnh viện, cơ quan nhà nước, địa danh công cộng, doanh thu công ty."""

# Prompt v6: same instructions and labels as v5, but a line format instead of JSON (~9 fewer output tokens per
# entity) and "each value once" (validate() already maps every occurrence). OUTPUT_FORMAT picks the prompt.
SYSTEM_PROMPT_LINES = """Bạn là bộ lọc dữ liệu nhạy cảm (PII) cho văn bản tiếng Việt. Đọc từng dòng và liệt kê MỌI thông tin nhạy cảm (tên người, ngày sinh, số giấy tờ, SĐT, email, tài khoản, mã số thuế, địa chỉ, bệnh, thu nhập), kể cả người thứ hai, thứ ba. Mỗi giá trị chỉ ghi một lần.
Trả lời DUY NHẤT theo dạng mỗi dòng một mục:
Nhãn: đoạn văn bản chép nguyên văn
Nếu không có gì nhạy cảm, chỉ trả lời: KHÔNG
Nhãn thuộc:
- Customer: tên người (cả bên ký, người bảo lãnh, cán bộ, người quản lý) và tên gọi tắt như "anh Tuấn", "chị Mai"
- IdentityNumber: số CCCD/CMND/hộ chiếu · Phone · Email · BankAccount: số tài khoản · TaxCode: chỉ phần số của mã số thuế
- Address: địa chỉ cụ thể của một cá nhân (không phải tỉnh/thành đứng riêng, không phải địa chỉ cửa hàng/công ty)
- DateOfBirth: ngày sinh của một người, chép phần ngày (ví dụ "05/09/1979")
- Health: tên bệnh hoặc tình trạng sức khỏe, chép ngắn gọn (ví dụ "đái tháo đường")
- Income: số tiền lương/thu nhập của một cá nhân, chép kèm đơn vị (ví dụ "12.000.000 đồng/tháng")
Đoạn văn bản phải được chép NGUYÊN VĂN. Không đưa tên công ty, ngân hàng, bệnh viện, cơ quan nhà nước, địa danh công cộng, doanh thu công ty."""
OUTPUT_FORMAT = "json"  # "json" (prompt v5) | "lines" (prompt v6)
LINE = re.compile(r"^\s*(?:[-*]\s*)?([A-Za-z]+)\s*:\s*(.+?)\s*$", re.M)


def system_prompt() -> str:
    return SYSTEM_PROMPT_LINES if OUTPUT_FORMAT == "lines" else SYSTEM_PROMPT


# Tolerant parsing: pull every complete {"label": .., "text": ..} object, even from truncated/malformed JSON.
OBJ = re.compile(r'\{\s*"label"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,\s*"text"\s*:\s*"((?:[^"\\]|\\.)*)"\s*\}')

# Format checks for labels where a wrong guess is detectable; failing ones stay masked as "Sensitive".
FORMAT = {
    "IdentityNumber": re.compile(r"^(\d{9}|\d{12}|[A-Z]\d{7,8})$"),
    "Phone": re.compile(r"^\+?\d{9,12}$"),
    "Email": re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$"),
    "BankAccount": re.compile(r"^\d{6,20}$"),
    "TaxCode": re.compile(r"^\d{10}(-\d{3})?$"),
    "DateOfBirth": re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\b(19|20)\d{2}\b"),
}
COMPACT = {"IdentityNumber", "Phone", "BankAccount"}  # ignore spaces/dots/dashes before the format check
# A model may merge several values into one item ("sỏi thận hai bên, đái tháo đường type 2"). If the whole item isn't
# verbatim, its parts still count when each part is (validate never accepts text that isn't in the chunk).
LIST_SEP = re.compile(r"\s*(?:[,;]|\bvà\b)\s*")


class DeadlineExceeded(Exception):
    pass


def parse(raw: str) -> list[tuple[str, str]] | None:
    """[(label, text)] or None if nothing parseable came back."""
    found = []
    for m in OBJ.finditer(raw):
        try:
            found.append((json.loads(f'"{m.group(1)}"'), json.loads(f'"{m.group(2)}"')))
        except json.JSONDecodeError:
            continue
    if found or '"entities"' in raw:
        return found
    found = [(lb, tx.strip().strip('"“”')) for lb, tx in LINE.findall(raw)]  # line format (prompt v6)
    if found or raw.strip().upper().startswith("KHÔNG"):
        return found
    return None


def validate(chunk: str, offset: int, items: list[tuple[str, str]]) -> list[Entity]:
    """Anti-hallucination: keep only spans copied verbatim from the chunk, at every place they occur."""
    out = []
    for label, item in items:
        item = item.strip()
        parts = [item] if item in chunk else [p for p in LIST_SEP.split(item) if p]
        for text in parts:
            out += _validated(chunk, offset, label, text)
    return out


# Health and Income only the LLM can see, so nothing checks them but this: on text it was not trained on (an English CV) the small
# browser model loops and calls "AI models" or "B.Eng" health. A health item needs a medical word within CONTEXT characters, an income
# item a number or a money word. On every hand-written eval text no real item is dropped (backend/distill/evalset.py, ENGLISH set).
CONTEXT = 160
MEDICAL_VI = "bệnh|viện|khám|chẩn đoán|điều trị|chữa|thuốc|viêm|ung thư|khối u|bướu|u|đau|sốt|mổ|phẫu thuật|sức khỏe|sức khoẻ|bác sĩ|y tế|bhyt|tiền sử|triệu chứng|hội chứng|khuyết tật|thương tật|mang thai|thai|sinh con|dự sinh|sảy thai|tâm lý|trầm cảm|tâm thần|lo âu|nghiện|ma túy|cai nghiện|hiv|xét nghiệm|dị ứng|huyết áp|tiểu đường|đái tháo đường|gãy|chấn thương|tai nạn|liệt|mù|khiếm thị|khiếm thính|điếc|câm|suy|phổi|gan|thận|máu|não|rối loạn|hen|lao|đột quỵ|phục hồi chức năng|ốm|giám định|thị lực|tự tử|tự làm đau|nhịp tim|ăn uống|béo phì|say rượu|nghỉ ốm|nằm viện|nhập viện|ra viện|xuất viện"
MEDICAL_EN = "hospital|clinic|doctor|physician|diagnos|treatment|treated|disease|illness|sick|medical|medicine|medication|surger|injur|fractur|cancer|tumou?r|diabet|blood|pregnan|disabilit|therap|symptom|patient|mental health|depress|anxiety|allerg|hiv|asthma|infect|wheelchair|pain|chronic|inpatient|outpatient"
MEDICAL = re.compile(rf"(?i)(?<!\w)(?:(?:{MEDICAL_VI})(?!\w)|(?:{MEDICAL_EN}))")
MONEY = re.compile(r"(?i)\d|triệu|tỷ|nghìn|ngàn|đồng|vnd|usd|\$|củ|lương|thu nhập|salary|income|wage|per month|/tháng|mỗi tháng|một tháng")


def plausible(chunk: str, start: int, end: int, label: str) -> bool:
    if label == "Income":
        return bool(MONEY.search(chunk[start:end]))
    if label == "Health":
        return bool(MEDICAL.search(chunk[max(0, start - CONTEXT):end + CONTEXT]))
    return True


def _validated(chunk: str, offset: int, label: str, text: str) -> list[Entity]:
    if len(text) < 2 or text not in chunk:
        return []  # invented or paraphrased -> dropped
    if label not in LABELS:
        label = "Sensitive"
    elif label in FORMAT:
        probe = re.sub(r"[\s.\-]", "", text) if label in COMPACT else text
        if not FORMAT[label].search(probe):
            label = "Sensitive"  # still masked (recall first), but not trusted as that type
    return [Entity(label, text, offset + m.start(), offset + m.end(), "llm", 0.9) for m in re.finditer(re.escape(text), chunk)
            if plausible(chunk, m.start(), m.end(), label)]


def chunks(text: str) -> list[tuple[int, str]]:
    """Line-aligned (offset, chunk) pieces of <= CHUNK_CHARS; each repeats the previous chunk's last line so
    a name sitting on the seam is seen whole at least once."""
    lines, pos = [], 0
    for line in text.splitlines(keepends=True):
        while len(line) > CHUNK_CHARS:  # ponytail: hard split of very long lines; seam names may be missed
            lines.append((pos, line[:CHUNK_CHARS]))
            pos, line = pos + CHUNK_CHARS, line[CHUNK_CHARS:]
        lines.append((pos, line))
        pos += len(line)
    out, cur = [], []
    for item in lines:
        if cur and sum(len(t) for _, t in cur) + len(item[1]) > CHUNK_CHARS:
            out.append(cur)
            cur = [cur[-1]] if len(cur) > 1 else []
        cur.append(item)
    if cur and (not out or cur != out[-1][-1:]):
        out.append(cur)
    return [(c[0][0], "".join(t for _, t in c)) for c in out if "".join(t for _, t in c).strip()]


class _Detector:
    """Shared loop: chunk -> generate -> parse -> validate. Backends provide generate(), _plan(), stream_chat()."""
    name = ""
    backend = ""
    stats: list[dict]

    def _plan(self) -> tuple[int, dict]:
        return 1, {}

    def raw_entities(self, chunk: str, max_new_tokens: int | None = None) -> list[dict]:
        """Unvalidated [{label, text}] for one chunk (smoke tests / warm-up)."""
        raw = self.generate([chunk], max_new_tokens or MAX_NEW_TOKENS)[0]
        return [{"label": lb, "text": tx} for lb, tx in parse(raw) or []]

    def detect(self, text: str, deadline: float | None = None) -> list[Entity]:
        """Validated entities for the whole text. Raises DeadlineExceeded between batches (never mid-GPU-call).
        Every chunk of the document is read by the model; nothing is skipped."""
        pieces = chunks(text)
        ents, parse_fail = [], 0
        self.stats = []
        batch_size, gen_kwargs = self._plan()
        for i in range(0, len(pieces), batch_size):
            if deadline is not None and time.monotonic() > deadline:
                raise DeadlineExceeded(f"deep scan quá thời gian ({i}/{len(pieces)} đoạn)")
            batch = pieces[i:i + batch_size]
            for (off, chunk), raw in zip(batch, self.generate([c for _, c in batch], **gen_kwargs)):
                items = parse(raw)
                if items is None:
                    parse_fail += 1
                    continue
                ents += validate(chunk, off, items)
        if parse_fail:
            log.warning("llm_parse_fail chunks=%d/%d", parse_fail, len(pieces))  # count only, never content
        return ents


class LLM(_Detector):
    """Hugging Face transformers backend (fp16 on the GPU)."""
    backend = "transformers"

    def __init__(self, name: str | None = None):
        self.name = name or MODEL  # read at load time so a profile/override can pick the model
        self.tok = AutoTokenizer.from_pretrained(self.name)
        self.tok.padding_side = "left"  # batched generation
        self.model = AutoModelForCausalLM.from_pretrained(self.name, dtype=torch.float16).to("cuda")
        if COMPILE:
            self.model.forward = torch.compile(self.model.forward, dynamic=True)
        self.stats: list[dict] = []  # per generate() call of the last detect(): token counts + seconds

    def _plan(self) -> tuple[int, dict]:
        if PROMPT_LOOKUP:
            return 1, {"prompt_lookup_num_tokens": PROMPT_LOOKUP, "max_matching_ngram_size": LOOKUP_NGRAM}
        return BATCH, {}

    def generate(self, texts: list[str], max_new_tokens: int | None = None, **gen_kwargs) -> list[str]:
        prompts = [self.tok.apply_chat_template(
            [{"role": "system", "content": system_prompt()}, {"role": "user", "content": t}],
            tokenize=False, add_generation_prompt=True, enable_thinking=False) for t in texts]
        enc = self.tok(prompts, return_tensors="pt", padding=True).to("cuda")
        t0 = time.perf_counter()
        with torch.inference_mode():
            out = self.model.generate(**enc, max_new_tokens=max_new_tokens or MAX_NEW_TOKENS, do_sample=False,
                                      **gen_kwargs)
        gen = out[:, enc["input_ids"].shape[1]:]
        n_out = (gen != self.model.generation_config.pad_token_id).sum(dim=1).tolist()
        self.stats.append({"batch": len(texts), "in_tokens": int(enc["attention_mask"].sum()),
                           "out_tokens": int(sum(n_out)), "max_out": int(max(n_out)),
                           "s": round(time.perf_counter() - t0, 3)})
        return self.tok.batch_decode(gen, skip_special_tokens=True)

    def stream_chat(self, messages: list[dict], max_new_tokens: int = 700):
        """Sync generator of text pieces for a chat (used by the simulated assistant in `local` mode)."""
        from transformers import TextIteratorStreamer
        prompt = self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                              enable_thinking=False)
        enc = self.tok([prompt], return_tensors="pt").to("cuda")
        streamer = TextIteratorStreamer(self.tok, skip_prompt=True, skip_special_tokens=True)
        worker = threading.Thread(target=self.model.generate, kwargs={
            **enc, "streamer": streamer, "max_new_tokens": max_new_tokens, "do_sample": False})
        worker.start()
        yield from streamer
        worker.join()


# One flag switches every speed setting. "baseline" is the configuration before the perf work.
PROFILES = {
    "baseline": {"BACKEND": "transformers", "MODEL": "Qwen/Qwen3-4B-Instruct-2507", "OUTPUT_FORMAT": "json",
                 "CHUNK_CHARS": 1200, "BATCH": 4, "PROMPT_LOOKUP": 0},
    "hf-fast": {"BACKEND": "transformers", "MODEL": "Qwen/Qwen3-4B-Instruct-2507", "OUTPUT_FORMAT": "lines",
                "CHUNK_CHARS": 2400, "BATCH": 4, "PROMPT_LOOKUP": 20, "LOOKUP_NGRAM": 3},
    "fast": {"BACKEND": "llama.cpp", "GGUF_REPO": "bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF",
             "GGUF_FILE": "Qwen_Qwen3-4B-Instruct-2507-Q8_0.gguf", "OUTPUT_FORMAT": "lines",
             "CHUNK_CHARS": 2400, "PROMPT_LOOKUP": 10},
}
BACKEND = "transformers"
GGUF_REPO = GGUF_FILE = ""
PROFILE = ""


def apply_profile(name: str):
    global PROFILE
    if name not in PROFILES:
        raise ValueError(f"unknown LLM profile {name!r}; choose one of {sorted(PROFILES)}")
    globals().update(PROFILES[name])
    PROFILE = name


def load() -> _Detector:
    """Model for the active profile. If llama.cpp isn't installed, fall back to the fastest transformers
    profile (still the same AI layer, just slower) and say so."""
    if BACKEND == "llama.cpp":
        try:
            from app.ai_llm_gguf import GgufLLM
            return GgufLLM()
        except ImportError as e:
            log.warning("llama.cpp backend unavailable (%s); falling back to profile hf-fast", e)
            apply_profile("hf-fast")
    return LLM()


apply_profile(config.LLM_PROFILE)
COMPILE = COMPILE or config.LLM_COMPILE
