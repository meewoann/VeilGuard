"""Reversible pseudonymization: value -> [Label_N], consistent per conversation; never sent to the AI or logs."""
import re
from collections import defaultdict

from app.entity import LABELS, Entity
from app.pii import TITLES

PLACEHOLDER = re.compile(r"\[([A-Za-z]+)_(\d+)\]")
NUMERIC = {"Phone", "IdentityNumber", "BankAccount", "TaxCode"}


def normalize(label: str, value: str) -> str:
    if label in NUMERIC:
        return re.sub(r"[\s.\-]", "", value)
    return " ".join(value.split()).casefold()


def cut_out(text: str, entities: list[Entity], spans: list[tuple[int, int]]) -> list[Entity]:
    """Entities without the parts that lie in spans (ascending); what is left of them stays."""
    out = []
    for e in entities:
        hits = [(s, t) for s, t in spans if s < e.end and e.start < t]
        if not hits:
            out.append(e)
            continue
        for a, b in zip([e.start] + [t for _, t in hits], [s for s, _ in hits] + [e.end]):
            while a < b and not text[a].isalnum():
                a += 1
            while b > a and not text[b - 1].isalnum():
                b -= 1
            if a < b:
                out.append(Entity(e.label, text[a:b], a, b, e.source, e.score, e.sources))
    return out


def mask_words(text: str, entities: list[Entity], words: list[str]) -> list[Entity]:
    """The user's own words (settings), always masked: entities (merged) plus every place a word occurs that they do not cover."""
    found = [m.span() for w in words for m in re.finditer(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.I)]
    found = [(s, t) for s, t in found if not any(e.start <= s and t <= e.end for e in entities)]
    spans: list[tuple[int, int]] = []
    for s, t in sorted(found, key=lambda x: (x[0], -x[1])):  # words that overlap each other are one
        if spans and s < spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], t))
        else:
            spans.append((s, t))
    out = cut_out(text, entities, spans) + [Entity("Sensitive", text[s:t], s, t, "user", 1.0, ("user",)) for s, t in spans]
    return sorted(out, key=lambda e: e.start)


class Vault:
    def __init__(self):
        self.by_key: dict[tuple[str, str], str] = {}  # (label, normalized value) -> placeholder
        self.by_ph: dict[str, str] = {}               # placeholder -> display value
        self.forms: dict[str, set[str]] = defaultdict(set)  # placeholder -> every surface form seen
        self.counters: dict[str, int] = defaultdict(int)

    def placeholder(self, label: str, value: str, ref: str | None = None) -> str:
        canonical = ref or value
        key = (label, normalize(label, canonical))
        if key not in self.by_key:
            self.counters[label] += 1
            ph = f"[{label}_{self.counters[label]}]"
            self.by_key[key] = ph
            self.by_ph[ph] = canonical
        ph = self.by_key[key]
        self.forms[ph].add(value)
        return ph

    def mask(self, text: str, entities: list[Entity]) -> str:
        ents = sorted(entities, key=lambda e: e.start)
        phs = [self.placeholder(e.label, e.text, e.ref) for e in ents]  # number in reading order
        for e, ph in reversed(list(zip(ents, phs))):                    # splice right-to-left
            text = text[:e.start] + ph + text[e.end:]
        return text

    def unmask(self, text: str) -> str:
        known = {ph.lower(): v for ph, v in self.by_ph.items()}  # models sometimes write [CUSTOMER_1]
        return PLACEHOLDER.sub(lambda m: known.get(m.group(0).lower(), m.group(0)), text)

    def hide(self, text: str) -> str:
        """The placeholders of this conversation blanked, same length: what the detectors see of a typed message."""
        return PLACEHOLDER.sub(lambda m: "…" * len(m.group()) if m.group() in self.by_ph else m.group(), text)

    def outside(self, text: str, entities: list[Entity]) -> list[Entity]:
        """Entities with the placeholders of this conversation cut out: a token stays as it is, anything found around it is still masked."""
        return cut_out(text, entities, [m.span() for m in PLACEHOLDER.finditer(text) if m.group() in self.by_ph])

    def known_entities(self, text: str) -> list[Entity]:
        """Values already in this conversation, found literally in new text even if detection misses them."""
        out = []
        for ph, forms in self.forms.items():
            label = PLACEHOLDER.match(ph).group(1)
            for form in forms:
                if len(form.split()) >= 2 or label != "Customer":
                    flags = re.I if label == "Customer" else 0
                    rx = rf"(?<!\w){re.escape(form)}(?!\w)"
                    group = 0
                else:  # a bare given name ("Anh") only counts after a title, or every "Anh" would be masked
                    flags, rx, group = 0, rf"(?i:\b(?:{TITLES}))\s+({re.escape(form)})\b", 1
                for m in re.finditer(rx, text, flags):
                    out.append(Entity(label, m.group(group), m.start(group), m.end(group), "vault",
                                      ref=self.by_ph[ph]))
        return out

    def leaks(self, text: str) -> list[str]:
        """Labels of known raw values still present in `text`. Last check before anything leaves the gateway.
        Bare given names are skipped: a title like "Anh" legitimately stays next to its placeholder."""
        found = set()
        for ph, forms in self.forms.items():
            label = PLACEHOLDER.match(ph).group(1)
            for form in forms:
                if len(form.split()) < 2 and not any(c.isdigit() or c == "@" for c in form):
                    continue
                flags = re.I if label == "Customer" else 0
                if re.search(rf"(?<!\w){re.escape(form)}(?!\w)", text, flags):
                    found.add(label)
        return sorted(found)


# ponytail: in-memory, per process, lost on restart and never evicted; move to Redis with a TTL for multi-worker.
VAULTS: dict[str, Vault] = {}


def apply_overrides(text: str, entities: list[Entity], overrides: dict | None) -> list[Entity]:
    """User review: drop entities they un-ticked, add spans they selected. Offsets are re-validated server-side."""
    if not overrides:
        return entities
    disabled = set(overrides.get("disabled", []))
    out = [e for e in entities if e.id not in disabled]
    for a in overrides.get("added", []):
        s, t, label = a.get("start"), a.get("end"), a.get("label")
        if not (isinstance(s, int) and isinstance(t, int) and 0 <= s < t <= len(text) and label in LABELS):
            raise ValueError(f"override không hợp lệ: {a}")
        out = [e for e in out if not (e.start < t and s < e.end)]  # user's span replaces anything it overlaps
        out.append(Entity(label, text[s:t], s, t, "user"))
    return sorted(out, key=lambda e: e.start)
