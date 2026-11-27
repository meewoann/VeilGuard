---
name: pseudonymization
description: Replace detected PII with reversible placeholders like [Customer_1] / [IdentityNumber_1] before text goes to an AI, and restore real values in the AI's reply. Use when writing backend/app/mask.py, the per-conversation vault, masking typed chat messages, or re-identifying LLM responses.
---

# Pseudonymization (mask → AI → unmask)

## Placeholder format

`[Label_N]`, e.g. `Nguyễn Văn Anh → [Customer_1]`, `001090012345 → [IdentityNumber_1]`.

- The **index** is required, even though the product spec says `[Customer]`. A contract with a borrower and a guarantor must stay distinguishable to the AI, and the index makes the reply reversible. The UI may *display* the plain `[Customer]` style if the user wants. The wire format keeps the index.
- **Consistent within a conversation:** the same value gets the same placeholder in every message and every file of that conversation.
- **Normalize the key** before lookup so trivial variants collapse: strip, collapse whitespace; for Phone/IdentityNumber/BankAccount drop spaces, dots and dashes (`0912 345 678` == `0912345678`); for Customer case-fold.

## Vault (per conversation, server-side)

```python
import re
from collections import defaultdict

PLACEHOLDER = re.compile(r"\[([A-Za-z]+)_(\d+)\]")

class Vault:
    def __init__(self):
        self.by_key: dict[tuple[str, str], str] = {}   # (label, normalized value) -> placeholder
        self.by_ph: dict[str, str] = {}                # placeholder -> original value (first seen)
        self.counters = defaultdict(int)

    def placeholder(self, label: str, value: str) -> str:
        key = (label, normalize(label, value))
        if key not in self.by_key:
            self.counters[label] += 1
            ph = f"[{label}_{self.counters[label]}]"
            self.by_key[key] = ph
            self.by_ph[ph] = value
        return self.by_key[key]

    def mask(self, text: str, entities) -> str:
        ents = sorted(entities, key=lambda e: e.start)
        phs = [self.placeholder(e.label, e.text) for e in ents]   # number in reading order
        for e, ph in reversed(list(zip(ents, phs))):              # splice right-to-left so offsets stay valid
            text = text[:e.start] + ph + text[e.end:]
        return text

    def unmask(self, text: str) -> str:
        return PLACEHOLDER.sub(lambda m: self.by_ph.get(m.group(0), m.group(0)), text)
```

- Store vaults in a dict keyed by `conversation_id`. `# ponytail: in-memory, lost on restart and per-process; move to Redis with TTL for multi-worker`.
- The vault **never** goes to the LLM, the browser logs, or app logs.

## Rules

- **Mask every outgoing message server-side.** PDF text and typed follow-ups ("Nguyễn Văn Anh có đủ điều kiện vay không?") both run `detect()` + `vault.mask()`. Also mask already-known vault values with exact matching, even if detection misses them in the new message (`known_values_pass`: for each `(label, value)` in the vault, replace literal occurrences).
- **User overrides:** the UI can un-toggle an entity (false positive) or add a manual one (selected text). Apply overrides as an entity list sent with the request. The server re-validates offsets against the text before masking.
- **Unmask only for display to the user.** The conversation history sent back to the LLM on the next turn stays **masked**. Keep two copies per message: `masked` (for LLM) and `display` (for UI).
- **Tolerate model edits to placeholders:** the AI may write `[Customer_1]'s` or wrap it in `**`. The regex handles that because it matches the bracket token anywhere. If the AI invents `[Customer_3]` that doesn't exist, leave it as is.
- Tell the assistant model (simulated cloud AI, see `chat-ui-simulator`) in its system prompt that bracketed tokens are anonymized placeholders it must keep verbatim.
- Entities from every detection source (`ner`, `llm`, `rule`, `propagated`, `user`) are masked the same way. `source` only matters for the UI.

## Tests (must exist)

- round trip: `unmask(mask(t)) == t` on every fixture
- consistency: same value in two messages → same placeholder; `0912 345 678` vs `0912345678` → same
- no raw value from `expected.json` appears in any masked output (the leak test, the most important one)
- typed follow-up containing a known name gets masked even if written in a way detection misses
