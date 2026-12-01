"""Simulated cloud AI. It only ever receives the masked payload the gateway built; no real AI service is called.

echo:  deterministic, quotes back what it received (tests, offline demos)
local: the on-device Qwen answers the masked conversation, proving anonymized text is still useful
"""
import asyncio
import re

from fastapi.concurrency import run_in_threadpool

from app.mask import PLACEHOLDER

SYSTEM_PROMPT = """Bạn là trợ lý AI. Trong văn bản người dùng gửi, thông tin nhạy cảm (nếu có) đã được thay bằng token dạng [Nhãn_Số].
- Viết thư, biểu mẫu thì điền token của người, số liệu trong tài liệu, ví dụ người nhận thư. Thông tin không có token thì để trong ngoặc tròn: (địa chỉ). Không tự tạo token mới.
- Người đang chat không phải người trong tài liệu: không dùng token để chào họ.
- Giữ nguyên các token khi nhắc đến (không dịch, không sửa, không đoán giá trị thật).
- Cùng một token luôn chỉ cùng một đối tượng.
- Không yêu cầu người dùng cung cấp giá trị thật."""

PLAIN_PROMPT = "Bạn là trợ lý AI."
ANSWER_LANG = {"vi": "tiếng Việt", "en": "tiếng Anh", "auto": "ngôn ngữ của câu hỏi cuối cùng"}


def system_prompt(messages: list[dict], lang: str = "vi", length: str = "short") -> str:
    """Placeholders are only explained when there are some: a model told about them greets people with [Customer_1]."""
    head = SYSTEM_PROMPT + "\n" if any(PLACEHOLDER.search(m["content"]) for m in messages) else PLAIN_PROMPT + " "
    return head + f"Trả lời {'chi tiết, đầy đủ' if length == 'detailed' else 'ngắn gọn'} bằng {ANSWER_LANG[lang]}."


ECHO_DELAY = 0.01  # seconds between streamed words, so the demo visibly streams
DOC = re.compile(r"<tài liệu>\n(.*?)\n</tài liệu>", re.S)


def echo_reply(payload: dict) -> str:
    last = payload["messages"][-1]["content"]
    doc = DOC.search(last)
    question = last.split("</tài liệu>")[-1].strip()
    tokens: dict[str, list[str]] = {}
    for m in payload["messages"]:
        for t in PLACEHOLDER.finditer(m["content"]):
            tokens.setdefault(t.group(1), [])
            if t.group(0) not in tokens[t.group(1)]:
                tokens[t.group(1)].append(t.group(0))
    lines = ["_(AI giả lập, chế độ echo: tôi chỉ nhắc lại những gì gateway đã gửi cho tôi.)_", ""]
    if doc:
        lines.append(f"Tôi nhận được một tài liệu dài {len(doc.group(1))} ký tự.")
    lines.append(f"Câu hỏi bạn gửi: “{question}”")
    if tokens:
        lines += ["", "Mọi thông tin nhạy cảm tôi thấy đều đã bị thay bằng mã:"]
        lines += [f"- **{label}**: {', '.join(v)}" for label, v in tokens.items()]
    else:
        lines.append("Tin nhắn không chứa mã thay thế nào.")
    lines += ["", "Tôi không thấy họ tên, số giấy tờ, số điện thoại hay bệnh án thật nào. "
                  "Bấm “Hiện dữ liệu thật” để VeilGuard đổi các mã về giá trị thật, ngay trên máy của bạn."]
    return "\n".join(lines)


async def stream_echo(payload: dict):
    for piece in re.findall(r"\S+\s*", echo_reply(payload)):
        yield piece
        await asyncio.sleep(ECHO_DELAY)


async def stream_local(llm, payload: dict, gpu_lock: asyncio.Lock, max_new_tokens: int = 700):
    """The on-device model answers the masked conversation (works with either LLM backend)."""
    msgs = [{"role": "system", "content": payload["system"]}] + payload["messages"]
    async with gpu_lock:
        pieces = iter(llm.stream_chat(msgs, max_new_tokens))
        while (piece := await run_in_threadpool(next, pieces, None)) is not None:
            if piece:
                yield piece


def reply(mode: str, payload: dict, llm, gpu_lock: asyncio.Lock):
    if mode == "local" and llm is not None:
        return stream_local(llm, payload, gpu_lock)
    return stream_echo(payload)
