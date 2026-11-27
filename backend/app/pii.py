"""Detection orchestrator: run layers -> merge -> propagate. AI layers are the core; rules are the safety net."""
import bisect
import re
from dataclasses import replace

from app import ai_ner, rules
from app.entity import Entity

TITLES = r"anh|chị|ông|bà|em|cô|chú|bác|cậu|dì|mợ|thím"
# Boundary tie-break only (after agreement and length): rules have exact formats, NER cleaner spans than LLM.
PRIORITY = {"user": 5, "rule": 4, "ner": 3, "llm": 2, "vault": 1, "propagated": 0}


def join_pages(pages: list[str]) -> tuple[str, list[int]]:
    starts, pos = [], 0
    for p in pages:
        starts.append(pos)
        pos += len(p) + 2
    return "\n\n".join(pages), starts


def page_of(starts: list[int], offset: int) -> int:
    """1-based page number for a character offset."""
    return bisect.bisect_right(starts, offset)


def merge(cands: list[Entity]) -> list[Entity]:
    """Union of all layers. On overlap keep the span more layers agree on, then the longer, then by priority."""
    def agreeing(e: Entity) -> set[str]:  # keeps sources from an earlier merge when merging again
        return {s for c in cands if c.label == e.label and c.overlaps(e) for s in (c.sources or (c.source,))}

    ranked = sorted(cands, key=lambda e: (-len(agreeing(e)), -(e.end - e.start), -PRIORITY.get(e.source, 0), e.start))
    accepted: list[Entity] = []
    for e in ranked:
        if not any(e.overlaps(a) for a in accepted):
            accepted.append(e)
    # ponytail: a losing overlapping span of a *different* label may leave a few chars unmasked; extend
    # the winner to the union of overlaps if this ever shows up in the leak test.
    return sorted((replace(a, sources=tuple(sorted(agreeing(a)))) for a in accepted), key=lambda e: e.start)


def _occurrences(text: str, value: str, label: str):
    """Other places the same value appears: case-insensitive for names, exact for everything else."""
    flags = re.I if label == "Customer" else 0
    for m in re.finditer(rf"(?<!\w){re.escape(value)}(?!\w)", text, flags):
        yield m.start(), m.end()


def propagate(text: str, ents: list[Entity]) -> list[Entity]:
    """Mask what no layer saw but we can infer: repeats of found values, and 'title + given name' short forms."""
    full_names = {}  # given name -> full name it refers to (first seen wins)
    for e in ents:
        if e.label == "Customer" and len(e.text.split()) >= 2:
            full_names.setdefault(e.text.split()[-1].title(), e.ref or e.text)

    new: list[Entity] = []
    for e in ents:
        if e.label == "Customer" and len(e.text.split()) == 1 and e.text in full_names:
            e = replace(e, ref=full_names[e.text])  # NER found "Hương": same person as "Khổng Thị Lan Hương"
        new.append(e)
        for s, t in _occurrences(text, e.text, e.label):
            if (s, t) == (e.start, e.end):
                continue
            new.append(Entity(e.label, text[s:t], s, t, "propagated", e.score, ref=e.ref or e.text))

    for given, full in full_names.items():
        for m in re.finditer(rf"(?i:\b(?:{TITLES}))\s+({re.escape(given)})\b", text):
            new.append(Entity("Customer", m.group(1), m.start(1), m.end(1), "propagated", 0.8, ref=full))
    return merge(new)


def detect(text: str, ner=None) -> tuple[list[Entity], dict]:
    """fast scan = rules + NER (+ propagation). Without the NER model it degrades to rules-only and says so."""
    layers = ["rule"]
    cands = rules.detect(text, names=ner is None)  # surname regex is only the fallback when NER is missing
    if ner is not None:
        cands += ai_ner.detect(ner, text)
        layers.append("ner")
    return propagate(text, merge(cands)), {"mode": "fast", "layers": layers}
