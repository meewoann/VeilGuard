"""Recall/precision of each detection layer and combination against fixtures/expected.json.

Run: .venv/bin/python backend/scripts/eval_layers.py   (needs the GPU for the NER layer)
A gold item counts as caught if any detected span overlaps it (masked = not leaked), whatever the label.
"""
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "fixtures"))

from app import ai_llm, ai_ner, pii, rules  # noqa: E402
from app.pdf import extract_text  # noqa: E402

FIXTURES = BACKEND / "fixtures"
CONTEXT_LABELS = {"Health", "Income"}  # only the LLM layer (step 3) can see these


def load_fixtures(holdout: bool = False) -> list[tuple[str, str, list[dict]]]:
    """The tuning set, or the hold-out set (never used to choose prompts/settings)."""
    import make_fixtures
    make_fixtures.build()
    expected = json.loads((FIXTURES / ("holdout_expected.json" if holdout else "expected.json")).read_text())
    return [(name, pii.join_pages(extract_text((FIXTURES / name).read_bytes()))[0], gold)
            for name, gold in expected.items()]


def gold_spans(text: str, gold: list[dict]) -> list[tuple[str, int, int]]:
    spans = []
    for g in gold:
        i = text.find(g["text"])
        while i != -1:
            spans.append((g["label"], i, i + len(g["text"])))
            i = text.find(g["text"], i + 1)
    return spans


def combos(ner, llm=None) -> dict:
    out = {"rules": lambda t: rules.detect(t)}
    if ner is not None:
        out["ner"] = lambda t: ai_ner.detect(ner, t)
        out["rules+ner"] = lambda t: pii.merge(rules.detect(t, names=False) + ai_ner.detect(ner, t))
        out["fast: rules+ner+prop"] = lambda t: pii.detect(t, ner)[0]
    if llm is not None:
        out["llm"] = lambda t: llm.detect(t)
        out["rules+ner+llm"] = lambda t: pii.merge(rules.detect(t, names=False) + ai_ner.detect(ner, t)
                                                    + llm.detect(t))
        out["deep: all + prop"] = lambda t: pii.detect(t, ner, llm)[0]
    return out


def score(fixtures, detect) -> dict:
    hit, total = defaultdict(int), defaultdict(int)
    tp = n_det = 0
    t0 = time.perf_counter()
    for _, text, gold in fixtures:
        ents = detect(text)
        spans = gold_spans(text, gold)
        n_det += len(ents)
        tp += sum(any(e.start < t and s < e.end for _, s, t in spans) for e in ents)
        for label, s, t in spans:
            total[label] += 1
            hit[label] += any(e.start < t and s < e.end for e in ents)
    scope = [lb for lb in total if lb not in CONTEXT_LABELS]
    return {
        "recall": sum(hit[lb] for lb in scope) / sum(total[lb] for lb in scope),
        "recall_all": sum(hit.values()) / sum(total.values()),
        "precision": tp / n_det if n_det else 1.0,
        "by_label": {lb: hit[lb] / total[lb] for lb in sorted(total)},
        "ms": round((time.perf_counter() - t0) * 1000),
    }


def main():
    import torch
    fixtures = load_fixtures()
    gpu = torch.cuda.is_available()
    ner = ai_ner.load(0) if gpu else None
    llm = ai_llm.load() if gpu else None  # active profile (VEILGUARD_LLM_PROFILE)
    if llm:
        llm.generate(["warm-up"], 5)
    results = {name: score(fixtures, fn) for name, fn in combos(ner, llm).items()}
    labels = sorted({lb for r in results.values() for lb in r["by_label"]})
    print(f"{'layers':22} {'recall':>6} {'recall*':>7} {'prec':>5} {'sec':>5}  " + " ".join(f"{lb[:7]:>7}" for lb in labels))
    for name, r in results.items():
        print(f"{name:22} {r['recall_all']:6.2f} {r['recall']:7.2f} {r['precision']:5.2f} {r['ms'] / 1000:5.1f}  "
              + " ".join(f"{r['by_label'][lb]:7.2f}" for lb in labels))
    print("recall = all labels; recall* = without Health/Income (context-only labels only the LLM can see)")
    if llm:
        print("\ndeep scan time per file:")
        for name, text, _ in fixtures:
            t0 = time.perf_counter()
            pii.detect(text, ner, llm)
            print(f"  {name:28} {len(text):5} chars  {time.perf_counter() - t0:5.1f} s")


if __name__ == "__main__":
    main()
