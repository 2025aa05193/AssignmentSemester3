"""NLU pipeline: preprocess -> extract entities -> mask -> classify intent.

Owner: Member 1 (NLU).

Public interface used by the dialogue manager:

    nlu = NLUPipeline.from_settings(repo, settings)
    result = nlu.parse("is inv 1012 paid?")
    result.intent, result.confidence, result.entities.first("invoice_ids")
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .entities import ALL_VENDORS, Entities, VendorLexicon, extract
from .intent_classifier import ML_INTENTS, IntentClassifier
from .llm_fallback import LLMFallback
from .preprocess import clean, is_gibberish
from .query_parser import looks_like_query

MASK_TOKENS = {"invoice_ids": "invoiceid", "payment_ids": "paymentid", "vendors": "vendorname",
               "dates": "datetoken", "amounts": "amounttoken"}


@dataclass
class NLUResult:
    text: str
    cleaned: str
    masked: str
    intent: str
    confidence: float
    source: str
    entities: Entities
    alternatives: list = field(default_factory=list)
    latency_ms: float = 0.0

    def as_dict(self) -> dict:
        return {"intent": self.intent, "confidence": round(self.confidence, 3), "source": self.source,
                "masked": self.masked, "alternatives": self.alternatives,
                "entities": self.entities.as_dict(), "latency_ms": round(self.latency_ms, 2)}


class NLUPipeline:
    def __init__(self, lexicon: VendorLexicon, train_path: Path, today: date, threshold: float = 0.45,
                 llm: LLMFallback | None = None):
        self.lexicon = lexicon
        self.today = today
        self.threshold = threshold
        self.llm = llm
        texts, labels = IntentClassifier.load_csv(train_path)
        masked = [self.mask(clean(t), extract(clean(t), lexicon, today)) for t in texts]
        self.classifier = IntentClassifier(masked, labels, threshold)

    @classmethod
    def from_settings(cls, repo, settings) -> "NLUPipeline":
        lexicon = VendorLexicon({vid: (v.name, v.aliases) for vid, v in repo.vendors.items()})
        llm = LLMFallback(settings.llm_provider, settings.llm_model, settings.openai_api_key,
                          settings.openai_base_url, settings.ollama_url)
        return cls(lexicon, settings.nlu_dir / "train.csv", settings.today,
                   settings.intent_threshold, llm)

    @staticmethod
    def mask(text: str, ents: Entities) -> str:
        spans = []
        for name, token in MASK_TOKENS.items():
            for v in getattr(ents, name):
                if name == "vendors" and v.value == ALL_VENDORS:
                    continue
                spans.append((v.start, v.start + len(v.raw), token))
        for start, end, token in sorted(spans, reverse=True):
            text = text[:start] + f" {token} " + text[end:]
        return " ".join(text.split())

    def parse(self, text: str) -> NLUResult:
        t0 = time.perf_counter()
        cleaned = clean(text)
        ents = extract(cleaned, self.lexicon, self.today)
        masked = self.mask(cleaned, ents)
        alternatives: list = []
        if not cleaned:
            intent, conf, source = "empty", 1.0, "rule"
        elif is_gibberish(cleaned) and not ents.has_slot_values():
            intent, conf, source = "out_of_scope", 1.0, "rule"
        else:
            rule = self.classifier.rule_intent(cleaned, ents.has_slot_values(), ents.option is not None,
                                               len(ents.invoice_ids), len(ents.payment_ids))
            if rule:
                intent, conf, source = rule, 1.0, "rule"
            else:
                pred = self.classifier.predict_ml(masked)
                intent, conf, source, alternatives = pred.intent, pred.confidence, "ml", pred.alternatives
                if conf < self.threshold:
                    llm_label = self.llm.classify(cleaned, ML_INTENTS) if self.llm else None
                    if llm_label:
                        intent, conf, source = llm_label, self.threshold, "llm"
                    elif looks_like_query(cleaned):
                        intent, conf, source = "data_query", self.threshold, "query_fallback"
                    else:
                        source = "ml_low_confidence"
        return NLUResult(text, cleaned, masked, intent, conf, source, ents, alternatives,
                         (time.perf_counter() - t0) * 1000)
