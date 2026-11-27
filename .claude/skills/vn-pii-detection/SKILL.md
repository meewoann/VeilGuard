---
name: vn-pii-detection
description: VeilGuard's AI-first PII detection pipeline for Vietnamese text: on-device NER + local LLM as the core, regex rules as safety net and validator, then propagation and merge. Use when writing backend/app/pii.py (orchestrator) or backend/app/rules.py, adding an entity type, fixing a false positive/negative, changing the merge policy, or measuring per-layer precision/recall.
---

# Vietnamese PII detection: AI-first pipeline

AI is the core. Rules are the safety net. All of it runs locally. How to load and run the models is in `local-ai-models`.

```
text ─┬─▶ [1] NER transformer (names, addresses)            ~50 ms  ┐
      ├─▶ [2] Local LLM (context: health, income, roles…)    ~5 s    ├─▶ [4] validate ─▶ [5] merge ─▶ [6] propagate ─▶ entities
      └─▶ [3] Rules (CCCD, phone, email, STK, MST…)          <1 ms   ┘
```

| # | Layer | Job | Why it's there |
|---|---|---|---|
| 1 | NER | `Customer`, `Address` | Best at Vietnamese names: ALL-CAPS, rare surnames, clean spans. Benchmark: caught a name the LLM missed |
| 2 | LLM | everything, especially `Health`, `Income`, short-name references, "is this location personal?" | Only layer that understands context. Benchmark: only layer to catch health and income |
| 3 | Rules | structured IDs | Formats with fixed structure, where regex is provably reliable; also the validator for 1–2 |
| 4 | Validate | drop non-verbatim LLM spans; relabel format-failing IDs to `Sensitive` | LLMs hallucinate |
| 5 | Merge | union of all layers, overlap resolution | Recall first: a miss is a leak |
| 6 | Propagate | mask every other occurrence of found values, plus `title + given name` short forms | "anh Anh" after "NGUYỄN VĂN ANH" (no layer caught it in the benchmark) |

Scan modes: `fast` = 1+3+4–6 (under 1 s), `deep` = all layers. The UI shows fast results first.

## Labels (fixed vocabulary; UI colors, placeholders and tests depend on it)

| Label | What | Main source |
|---|---|---|
| `Customer` | Person's name, incl. short references | NER, LLM, propagation |
| `IdentityNumber` | CCCD 12 digits, CMND 9 (anchored), passport (anchored) | Rules, LLM |
| `Phone` / `Email` | | Rules, LLM |
| `BankAccount` / `TaxCode` | | Rules (anchored), LLM |
| `Address` | Personal address (not a lone province/city) | NER (merged LOCATION), rules (anchored), LLM |
| `DateOfBirth` | | Rules (anchored), LLM |
| `Health` | Diseases, medical conditions | LLM |
| `Income` | Salary, personal income | LLM |
| `Sensitive` | LLM flagged it but the label is unknown or the format failed validation | Validator |

A new label goes into this table, the LLM prompt, the UI color map and the tests in the same change.

## Entity shape

```python
@dataclass(frozen=True)
class Entity:
    label: str
    text: str
    start: int          # offsets into the original (NFC) text
    end: int
    source: str         # "ner" | "llm" | "rule" | "propagated" | "user"
    score: float        # NER score; 1.0 for rules; 0.9 for validated LLM
```
`source` and `score` are shown in the UI review modal (🤖 NER · 🧠 LLM · 📏 rule). This is what makes the demo show that AI is doing the work.

## Merge policy

- Union, then overlap resolution: when spans overlap, prefer the one confirmed by **more sources**, then the longer span, then layer priority `rule > ner > llm` for boundaries (rules have exact boundaries; NER boundaries are cleaner than LLM ones, e.g. it drops the title "bà").
- Keep the list of agreeing sources on the merged entity (`sources: ["ner","llm"]`) for the UI.
- Never drop an entity only because a single layer found it.

## Rules layer (`backend/app/rules.py`)

`patterns.py` in this folder is the verified reference (`.venv/bin/python patterns.py` runs its self-check). Copy it into `backend/app/rules.py`. Its surname-based name regex stays as a **fallback** for `fast` mode when CUDA is missing, not as the primary name detector.

## Hard rules

- Never call a cloud AI to detect PII. That is the leak we're preventing.
- Ambiguous bare numbers (9–10 digits) need an anchor keyword in the rules layer. The LLM may still flag them from context, and that's fine.
- Recall over precision. A falsely masked word can be un-toggled in the UI; a leak can't be undone.
- Input is NFC-normalized (see `pdf-text-extraction`).

## Evaluation (`backend/tests/test_pii.py` + `backend/scripts/eval_layers.py`)

`backend/fixtures/expected.json` holds gold entities per fixture. Report recall/precision **per layer and per combination**, which is the headline result of the demo:

```
layers                 recall  prec   Customer  Health  Income      (measured 2026-11-28, 3 fixtures)
rules                    0.67  1.00      0.40    0.00    0.00
fast: rules+ner+prop     0.87  0.96      1.00    0.00    0.00
llm                      0.93  1.00      0.80    1.00    1.00
deep: all + prop         1.00  0.97      1.00    1.00    1.00   ← target: ≥ 0.95, 1.00 on ID/Phone/Email/BankAccount
```

The LLM layer is non-deterministic only in theory (greedy decoding), but mark LLM-dependent tests `@pytest.mark.gpu` so the rest of the suite runs anywhere.
