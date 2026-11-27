"""Vietnamese NER transformer (on-device). Step 1: load + raw call. Label mapping/merging comes in step 2."""
from transformers import pipeline

MODEL = "NlpHUST/ner-vietnamese-electra-base"


def load(device: int = 0):
    return pipeline("token-classification", model=MODEL, aggregation_strategy="simple", device=device)


def raw(ner, text: str) -> list[dict]:
    """[{group, score, start, end, text}] with offsets into `text`."""
    return [
        {"group": e["entity_group"], "score": float(e["score"]), "start": e["start"], "end": e["end"],
         "text": text[e["start"]:e["end"]]}
        for e in ner(text)
    ]
