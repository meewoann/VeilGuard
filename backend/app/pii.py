"""Detection orchestrator: run layers -> merge -> propagate. AI layers are the core; rules are the safety net."""
import bisect
import logging
import re
from dataclasses import replace

from app import ai_llm, ai_ner, rules
from app.entity import Entity

log = logging.getLogger("veilguard.pii")
UNCERTAIN = 0.3  # score for spans the AI layers disagree on: still masked, flagged for the user to review

TITLES = r"anh|chị|ông|bà|em|cô|chú|bác|cậu|dì|mợ|thím"
TITLE_PREFIX = re.compile(rf"^(?:{TITLES})\s+(?=\S)", re.I)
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
    """Union of all layers. On overlap keep the span more layers agree on, then a specific label over the generic
    "Sensitive", then the longer span, then layer priority."""
    by_label: dict[str, list[Entity]] = {}  # sorted by start, so overlaps are found without scanning every candidate
    for c in sorted(cands, key=lambda c: c.start):
        by_label.setdefault(c.label, []).append(c)
    starts = {lb: [c.start for c in cs] for lb, cs in by_label.items()}
    longest = {lb: max(c.end - c.start for c in cs) for lb, cs in by_label.items()}

    def agreeing(e: Entity) -> set[str]:  # keeps sources from an earlier merge when merging again
        lo = bisect.bisect_left(starts[e.label], e.start - longest[e.label])
        hi = bisect.bisect_left(starts[e.label], e.end)
        return {s for c in by_label[e.label][lo:hi] if c.overlaps(e) for s in (c.sources or (c.source,))}

    ranked = sorted(cands, key=lambda e: (-len(agreeing(e)), e.label == "Sensitive", -(e.end - e.start),
                                          -PRIORITY.get(e.source, 0), e.start))
    accepted: list[Entity] = []  # sorted and disjoint: only the two neighbours can overlap a newcomer
    at: list[int] = []
    for e in ranked:
        i = bisect.bisect_left(at, e.start)
        if not any(e.overlaps(a) for a in accepted[max(i - 1, 0):i + 1]):
            accepted.insert(i, e)
            at.insert(i, e.start)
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
    places: dict[tuple, list] = {}  # (label, text) -> where else it stands
    seen: set[tuple] = set()        # a repeated value is inferred once per place, however often it was found
    for e in ents:
        if e.label == "Customer" and len(e.text.split()) == 1 and e.text in full_names:
            e = replace(e, ref=full_names[e.text])  # NER found "Hương": same person as "Khổng Thị Lan Hương"
        new.append(e)
        key = (e.label, e.text)
        if key not in places:
            places[key] = list(_occurrences(text, *reversed(key)))
        for s, t in places[key]:
            if (s, t) == (e.start, e.end) or (e.label, s, t) in seen:
                continue
            seen.add((e.label, s, t))
            new.append(Entity(e.label, text[s:t], s, t, "propagated", e.score, ref=e.ref or e.text))

    for given, full in full_names.items():
        for m in re.finditer(rf"(?i:\b(?:{TITLES}))\s+({re.escape(given)})\b", text):
            new.append(Entity("Customer", m.group(1), m.start(1), m.end(1), "propagated", 0.8, ref=full))
    return merge(new)


def strip_title(e: Entity) -> Entity:
    """'bà Khổng Thị Lan Hương' -> 'Khổng Thị Lan Hương'. Layers disagree on whether the title belongs to the
    span (the LLM keeps it, NER drops it); without this the same person gets two placeholders. The title itself
    is not PII and stays visible, which also keeps the masked sentence natural ("bà [Customer_2]")."""
    m = TITLE_PREFIX.match(e.text) if e.label == "Customer" else None
    return replace(e, text=e.text[m.end():], start=e.start + m.end()) if m else e


def flag_disagreements(ents: list[Entity]) -> list[Entity]:
    """An Address only the NER saw (no label anchor, and the LLM read it without confirming) is likely a public
    or business place ("số 1 Lê Lợi, TP Huế"). Keep it masked, lower the score so the UI asks the user."""
    return [replace(e, score=UNCERTAIN) if e.label == "Address" and e.sources == ("ner",) else e for e in ents]


def detect(text: str, ner=None, llm=None, deadline: float | None = None) -> tuple[list[Entity], dict]:
    """fast = rules + NER (+ propagation); deep = fast + the local LLM. Reports what actually ran: without NER it
    degrades to rules-only, and an LLM failure/timeout returns the fast result with a warning, never "deep"."""
    layers, warnings = ["rule"], []
    cands = rules.detect(text, names=ner is None)  # surname regex is only the fallback when NER is missing
    if ner is not None:
        cands += ai_ner.detect(ner, text)
        layers.append("ner")
    deep = False
    if llm is not None:
        try:
            cands += llm.detect(text, deadline)
            layers.append("llm")
            deep = True
        except ai_llm.DeadlineExceeded as e:
            warnings.append(str(e))
        except Exception as e:
            log.exception("llm layer failed")
            warnings.append(f"Lớp LLM lỗi ({type(e).__name__}), chỉ có kết quả fast")
    ents = propagate(text, merge([strip_title(e) for e in cands]))
    if deep:
        ents = flag_disagreements(ents)
    return ents, {"mode": "deep" if deep else "fast", "layers": layers, "warnings": warnings}
