"""Fine-tune Qwen3-0.6B (LoRA, merged) on the synthetic documents to list PII the way the browser pipeline expects.

Run: .venv/bin/python backend/distill/train.py [--base Qwen/Qwen3-0.6B] [--out data/distill/student] [--epochs 3] [--forms 6000]
"""
import argparse
import json
import math
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from distill import evalset, forms  # noqa: E402
from distill.prompt import SYSTEM  # noqa: E402

INCOME = re.compile(r"(?:lương|thu nhập|trợ cấp|kiếm được|thù lao)[^.\n\d]{0,45}?(\d[\d.,]*\s*(?:triệu(?: rưỡi)?(?: đồng)?|đồng|đ|VNĐ|VND|USD|tr|tỷ đồng)(?:\s*/\s*(?:tháng|năm|ngày)|\s+(?:mỗi|một)\s+(?:tháng|năm|ngày))?)(?!\w)", re.I)


def holdout_values() -> list[str]:
    vals = [g["text"] for docs in (evalset.DOCS, evalset.TEST, evalset.ENGLISH) for _, _, gold in evalset.load(docs) for g in gold if g["label"] == "Customer"]
    for f in ("expected.json", "holdout_expected.json"):
        vals += [g["text"] for gold in json.loads((ROOT / "backend/fixtures" / f).read_text()).values() for g in gold if g["label"] == "Customer"]
    full = lambda x: len(x.split()) == 2 and all(w[0].isupper() for w in x.split()) and x.split()[0].lower() not in ("anh", "chị", "bà", "ông", "em", "cô", "chú", "bác")
    return [x for x in vals if len(x.split()) >= 3 or full(x)]


def clean_gold(text, gold, neg):
    gold = [(lb, x) for lb, x in gold if x in text and "\n" not in x]
    if not neg:
        for m in INCOME.finditer(text):
            if not any(m.group(1) in x or x in m.group(1) for _, x in gold): gold.append(("Income", m.group(1)))
    # a value inside a longer one of the same label adds nothing unless it also stands alone
    out = [(lb, x) for lb, x in gold if not any(x != y and x in y and lb == l2 and text.count(x) == text.count(y) for l2, y in gold)]
    return sorted(set(out), key=lambda g: (text.find(g[1]), g[0]))


def target(gold): return "\n".join(f"{lb}: {x}" for lb, x in gold) or "KHÔNG"


def dataset(n_forms, seed=5):
    r, rows, bad = random.Random(seed), [], holdout_values()
    for name in ("teacher.jsonl", "teacher_en.jsonl"):  # Vietnamese (gen.py), English and mixed (gen_en.py, if made)
        path = ROOT / "data/distill" / name
        for line in (open(path, encoding="utf-8") if path.exists() else []):
            d = json.loads(line)
            rows.append((d["text"], clean_gold(d["text"], d["gold"], d["neg"])))
    n_teacher = len(rows)
    for _ in range(n_forms):
        d = forms.make(r); rows.append((d["text"], clean_gold(d["text"], d["gold"], True)))
    rows = [x for x in rows if len(x[0]) <= 2300 and not any(b.lower() in x[0].lower() for b in bad)]
    extra = []
    for _ in range(len(rows) // 5):  # two documents in one chunk, and chunks that start and end in the middle of a document
        (a, ga), (b, gb) = r.sample(rows, 2)
        if r.random() < .5 and len(a) + len(b) < 2300: t, g = a + "\n\n" + b, ga + gb
        else:
            lines = a.split("\n"); i = r.randint(0, len(lines) // 2); t, g = "\n".join(lines[i:r.randint(i + 1, len(lines))]), ga
        if len(t) >= 20: extra.append((t, clean_gold(t, g, True)))
    rows += extra
    r.shuffle(rows)
    print(f"{len(rows)} examples ({n_teacher} teacher), {sum(not g for _, g in rows)} without PII", flush=True)
    return rows


def main():
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="Qwen/Qwen3-0.6B"); ap.add_argument("--out", default=str(ROOT / "data/distill/student"))
    ap.add_argument("--epochs", type=int, default=3); ap.add_argument("--forms", type=int, default=6000); ap.add_argument("--rank", type=int, default=64)
    ap.add_argument("--lr", type=float, default=3e-4); ap.add_argument("--tokens", type=int, default=2400, help="per step (12 GB: 2400)"); ap.add_argument("--accum", type=int, default=2); ap.add_argument("--ckpt", action="store_true")
    a = ap.parse_args()
    torch.manual_seed(0)
    tok = AutoTokenizer.from_pretrained(a.base)
    model = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, attn_implementation="sdpa").to("cuda")
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0, target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"], task_type="CAUSAL_LM"))
    for p in model.parameters():
        if p.requires_grad: p.data = p.data.float()
    if a.ckpt: model.enable_input_require_grads(); model.gradient_checkpointing_enable()
    data = []
    for text, gold in dataset(a.forms):
        p = tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        pi, ti = tok(p)["input_ids"], tok(target(gold) + "<|im_end|>")["input_ids"]
        if len(pi) + len(ti) <= 1900: data.append((pi, ti))
    rng = random.Random(0)

    def batches():
        order = sorted(range(len(data)), key=lambda i: len(data[i][0]) + len(data[i][1]) + rng.random() * 60)
        out, cur = [], []
        for i in order:
            n = len(data[i][0]) + len(data[i][1])
            if cur and n * (len(cur) + 1) > a.tokens: out.append(cur); cur = []
            cur.append(i)
        out.append(cur); rng.shuffle(out)
        return out

    total = len(batches()) * a.epochs // a.accum
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=.01)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / 60) * (.05 + .95 * .5 * (1 + math.cos(math.pi * min(1, s / total)))))
    step, t0, run = 0, time.time(), 0
    model.train()
    for ep in range(a.epochs):
        for b in batches():
            L = max(len(data[i][0]) + len(data[i][1]) for i in b)
            ids = torch.full((len(b), L), tok.pad_token_id); lab = torch.full((len(b), L), -100); mask = torch.zeros((len(b), L), dtype=torch.long)
            for k, i in enumerate(b):
                p, t = data[i]; n = len(p) + len(t)
                ids[k, :n] = torch.tensor(p + t); lab[k, len(p):n] = torch.tensor(t); mask[k, :n] = 1
            with torch.autocast("cuda", dtype=torch.bfloat16):
                h = model.get_base_model().model(input_ids=ids.cuda(), attention_mask=mask.cuda()).last_hidden_state
                keep = (lab[:, 1:] != -100).cuda()  # logits only where there is a target: the vocabulary is large
                loss = torch.nn.functional.cross_entropy(model.get_base_model().lm_head(h[:, :-1][keep]).float(), lab[:, 1:].cuda()[keep])
            (loss / a.accum).backward()
            step += 1
            if step % a.accum == 0:
                torch.nn.utils.clip_grad_norm_((p for p in model.parameters() if p.requires_grad), 1.0)
                opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
            run = .98 * run + .02 * loss.item() if step > 1 else loss.item()
            if step % 100 == 0: print(f"ep {ep} {step // a.accum}/{total} loss {run:.4f} {time.time() - t0:.0f}s", flush=True)
        m = model
    m = model.merge_and_unload().to(torch.bfloat16)
    m.config.use_cache = True
    m.save_pretrained(a.out); tok.save_pretrained(a.out)
    print("saved", a.out)


if __name__ == "__main__":
    main()
