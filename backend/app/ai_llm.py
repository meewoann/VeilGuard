"""Local LLM (on-device) for contextual PII. Step 1: load + raw call. Chunking/validation comes in step 3."""
import json

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = "Qwen/Qwen3-4B-Instruct-2507"

# The exact prompt used in the 2026-11-28 benchmark (see local-ai-models skill).
SYSTEM_PROMPT = """Bạn là bộ lọc dữ liệu nhạy cảm (PII) cho văn bản tiếng Việt. Trả về DUY NHẤT một JSON:
{"entities":[{"label":..., "text":...}]}
label thuộc: Customer (tên người, kể cả tên gọi tắt như "anh Anh" nếu chỉ người đã nêu), IdentityNumber, Phone, Email, BankAccount, TaxCode, Address (địa chỉ cụ thể của cá nhân, không phải tên tỉnh/thành đứng riêng), DateOfBirth, Health (bệnh, tình trạng sức khỏe), Income (thu nhập, lương cá nhân).
"text" phải được chép NGUYÊN VĂN từ văn bản. Không đưa tên công ty, ngân hàng, bệnh viện, cơ quan nhà nước, địa danh công cộng."""


class LLM:
    def __init__(self, name: str = MODEL):
        self.tok = AutoTokenizer.from_pretrained(name)
        self.model = AutoModelForCausalLM.from_pretrained(name, dtype=torch.float16).to("cuda")

    def raw_entities(self, chunk: str, max_new_tokens: int = 600) -> list[dict]:
        """Unvalidated [{label, text}] from the model; [] if the output isn't parseable JSON."""
        msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": chunk}]
        ids = self.tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt",
                                           return_dict=True).to("cuda")
        with torch.inference_mode():
            out = self.model.generate(**ids, max_new_tokens=max_new_tokens, do_sample=False)
        raw = self.tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
        try:
            ents = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])["entities"]
        except (ValueError, KeyError, TypeError):
            return []
        return [e for e in ents if isinstance(e, dict) and isinstance(e.get("text"), str)]
