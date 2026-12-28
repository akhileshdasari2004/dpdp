"""Optional alternative multilingual NER model, used as a union with the production detector.

Off by default. It is enabled only when GDS_NER_MODEL_DIR points to a local copy of a model, and it needs the
optional packages in requirements-optional-ner.txt (torch, transformers). Neither is in the core dependency set,
so a default install does not change. The model is used for PERSON and LOCATION spans only. Its spans are added
where they do not overlap any production span, so structured recognisers always keep priority.

Licence and training-data status of the evaluated model are recorded in docs/license-inventory.md.
"""

from __future__ import annotations

import time

NER_LABEL_TO_TYPE = {"PER": "PERSON", "LOC": "LOCATION", "ORG": "ORGANIZATION"}
ADDED_TYPES = ("PERSON", "LOCATION")


class NerUnavailable(RuntimeError):
    """Raised when the optional model is configured but its packages or files are missing. Never includes text."""


class NerModel:
    def __init__(self, model_dir: str) -> None:
        try:
            from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline
        except ImportError:
            raise NerUnavailable("optional NER packages are not installed") from None
        try:
            tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
            model = AutoModelForTokenClassification.from_pretrained(model_dir, local_files_only=True)
        except Exception:
            raise NerUnavailable("optional NER model could not be loaded from GDS_NER_MODEL_DIR") from None
        started = time.perf_counter()
        self.pipe = pipeline("ner", model=model, tokenizer=tokenizer, aggregation_strategy="simple", device=-1)
        self.load_seconds = round(time.perf_counter() - started, 2)

    def spans(self, text: str) -> list[tuple[str, int, int]]:
        from gds.detection import _skip_person_prefix, _trim_model_span

        out: list[tuple[str, int, int]] = []
        for result in self.pipe(text[:4000]):  # documents are short; the cap bounds work per request
            entity = NER_LABEL_TO_TYPE.get(result["entity_group"])
            if entity not in ADDED_TYPES:
                continue
            trimmed = _trim_model_span(text, int(result["start"]), int(result["end"]))
            if trimmed is None:
                continue
            start, end = trimmed
            if entity == "PERSON":
                start = _skip_person_prefix(text, start, end)
                if start >= end:
                    continue
            out.append((entity, start, end))
        return out
