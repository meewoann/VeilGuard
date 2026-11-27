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

from app import ai_ner, pii, rules  # noqa: E402
from app.pdf import extract_text  # noqa: E402

FIXTURES = BACKEND / "fixtures"
CONTEXT_LABELS = {"Health", "Income"}  # only the LLM layer (step 3) can see these


def load_fixtures() -> list[tuple[str, str, list[dict]]]:
    import make_fixtures
    make_fixtures.build()
    expected = json.loads((FIXTURES / "expected.json").read_text())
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


def combos(ner) -> dict:
    out = {"rules": lambda t: rules.detect(t)}
    if ner is not None:
        out["ner"] = lambda t: ai_ner.detect(ner, t)
        out["rules+ner"] = lambda t: pii.merge(rules.detect(t, names=False) + ai_ner.detect(ner, t))
        out["rules+ner+propagation"] = lambda t: pii.detect(t, ner)[0]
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
        "precision": tp / n_det if n_det else 1.0,
        "by_label": {lb: hit[lb] / total[lb] for lb in sorted(total)},
        "ms": round((time.perf_counter() - t0) * 1000),
    }


def main():
    import torch
    fixtures = load_fixtures()
    ner = ai_ner.load(0) if torch.cuda.is_available() else None
    results = {name: score(fixtures, fn) for name, fn in combos(ner).items()}
    labels = sorted({lb for r in results.values() for lb in r["by_label"]})
    print(f"{'layers':24} {'recall*':>8} {'precision':>9} {'ms':>6}  " + " ".join(f"{lb[:8]:>8}" for lb in labels))
    for name, r in results.items():
        print(f"{name:24} {r['recall']:8.2f} {r['precision']:9.2f} {r['ms']:6}  "
              + " ".join(f"{r['by_label'][lb]:8.2f}" for lb in labels))
    print("* recall excludes Health/Income (context-only labels, added by the LLM layer in step 3)")


if __name__ == "__main__":
    main()
