"""Compare LLM layers on the hand-written eval set (evalset.py) and the fixtures: the LLM alone and the whole pipeline.

Run: .venv/bin/python backend/distill/evaluate.py 4b              (Qwen3-4B GGUF Q8, server prompt)
     .venv/bin/python backend/distill/evaluate.py data/distill/student
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend/scripts"))
from distill import evalset  # noqa: E402
from distill.prompt import SYSTEM  # noqa: E402


class Student:
    """Same loop as the browser: chunk (2400 chars) -> greedy generate -> parse -> validate."""
    def __init__(self, path):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(path)
        self.model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16).to("cuda").eval()

    def generate(self, chunk):
        ids = self.tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": chunk}], add_generation_prompt=True, enable_thinking=False, return_tensors="pt", return_dict=True).to("cuda")
        with self.torch.inference_mode(): out = self.model.generate(**ids, max_new_tokens=700, do_sample=False)
        return self.tok.decode(out[0, ids["input_ids"].shape[1]:], skip_special_tokens=True)

    def detect(self, text, deadline=None):
        from app import ai_llm
        ai_llm.CHUNK_CHARS, ents = 2400, []
        for off, chunk in ai_llm.chunks(text): ents += ai_llm.validate(chunk, off, ai_llm.parse(self.generate(chunk)) or [])
        return ents


def report(name, llm, ner):
    import eval_layers as ev
    from app import pii
    sets = {"eval": evalset.load(), "test": evalset.load(evalset.TEST), "english": evalset.load(evalset.ENGLISH), "fixtures": ev.load_fixtures() + ev.load_fixtures(holdout=True)}
    out = {}
    for sname, docs in sets.items():
        t = time.time()
        alone, full = {}, {}
        cache = {text: llm.detect(text) for _, text, _ in docs}
        secs = time.time() - t
        class Cached:  # one LLM pass, two scores
            def detect(self, text, deadline=None): return list(cache[text])
        alone = ev.score(docs, lambda x: pii.merge(cache[x])); full = ev.score(docs, lambda x: pii.detect(x, ner, Cached())[0])
        out[sname] = {"llm": alone, "deep": full, "seconds": round(secs, 1)}
        print(f"== {name} on {sname} ({secs:.1f}s)")
        for k, r in (("llm alone", alone), ("deep", full)):
            print(f"  {k:10} recall {r['recall_all']:.3f}  precision {r['precision']:.3f}  Health {r['by_label'].get('Health', 1):.3f} Income {r['by_label'].get('Income', 1):.3f} Customer {r['by_label'].get('Customer', 1):.3f} Address {r['by_label'].get('Address', 1):.3f}")
        if "-v" in sys.argv:
            for dname, text, gold in docs:
                ents = pii.detect(text, ner, Cached())[0]
                miss = [(lb, text[s:t]) for lb, s, t in ev.gold_spans(text, gold) if not any(e.start < t and s < e.end for e in ents)]
                spans = ev.gold_spans(text, gold)
                fp = [(e.label, e.text, e.source) for e in ents if not any(e.start < t and s < e.end for _, s, t in spans)]
                if miss or fp: print(f"   {dname}: MISS {miss}  FP {fp}")
    return out


def main():
    which = [a for a in sys.argv[1:] if not a.startswith("-")][0]
    if which == "4b":
        from app import ai_llm
        ai_llm.apply_profile("fast"); llm = ai_llm.load()
    else: llm = Student(which)
    from app import ai_ner
    res = report(which, llm, ai_ner.load(-1))
    p = ROOT / "logs/perf"; p.mkdir(parents=True, exist_ok=True)
    (p / f"distill_{Path(which).name}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
