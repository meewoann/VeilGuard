from dataclasses import dataclass, field

# Fixed vocabulary: UI colors, placeholders, the LLM prompt and tests depend on it.
LABELS = ("Customer", "IdentityNumber", "Phone", "Email", "BankAccount", "TaxCode", "Address", "DateOfBirth",
          "Health", "Income", "Sensitive")


@dataclass(frozen=True)
class Entity:
    label: str
    text: str
    start: int          # offsets into the original (NFC) text
    end: int
    source: str = "rule"  # rule | ner | llm | propagated | vault | user
    score: float = 1.0
    sources: tuple[str, ...] = field(default=())  # every layer that agreed (filled by the merge step)
    ref: str | None = None  # value whose placeholder this reuses (e.g. "Anh" -> "NGUYỄN VĂN ANH")

    @property
    def id(self) -> str:
        return f"{self.start}-{self.end}-{self.label}"

    def overlaps(self, other: "Entity") -> bool:
        return self.start < other.end and other.start < self.end
