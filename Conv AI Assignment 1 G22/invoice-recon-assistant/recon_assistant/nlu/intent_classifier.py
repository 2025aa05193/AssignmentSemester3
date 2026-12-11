"""Hybrid intent classifier: high-precision rules first, then a TF-IDF + logistic
regression model, then (optionally) an LLM fallback for low-confidence inputs.

Owner: Member 1 (NLU).

Why hybrid:
* Rules catch short dialogue-control turns ("yes", "option 2", "I meant Globex")
  that a bag-of-words model cannot learn from a few hundred examples.
* The ML model generalises across phrasings of task intents and returns a
  calibrated probability, which the dialogue manager uses to decide whether to
  act or to ask the user to rephrase.
* Entities are masked before classification (INV-1012 -> invoiceid), so the model
  learns the *shape* of a request rather than particular ids or vendor names.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from .preprocess import for_classifier

ML_INTENTS = ["greet", "goodbye", "help", "invoice_status", "reconcile", "outstanding_balance",
              "overdue_invoices", "unmatched_payments", "review_queue", "manual_match", "export_report",
              "out_of_scope", "unsupported_action"]
RULE_INTENTS = ["affirm", "deny", "choose_option", "correction", "followup", "cancel"]
ALL_INTENTS = ML_INTENTS + RULE_INTENTS

AFFIRM_RE = re.compile(r"^\s*(yes|yeah|yep|yup|y|sure|ok|okay|correct|right|confirm(ed)?|go ahead|"
                       r"that'?s right|exactly|absolutely|please do|do it|haan|ha)\b[\s.!]*(please)?[\s.!]*$",
                       re.IGNORECASE)
DENY_RE = re.compile(r"^\s*(no|nope|nah|n|neither|none( of (them|these))?|not really|wrong|incorrect|"
                     r"that'?s wrong|don'?t)\b[\s.!,]*(thanks?|thank you)?[\s.!]*$", re.IGNORECASE)
CANCEL_RE = re.compile(r"^\s*(cancel|stop|never ?mind|forget it|start over|reset)\b", re.IGNORECASE)
CORRECTION_RE = re.compile(r"\b(i meant|i mean|meant to say|actually|sorry|instead|correction|not\s+\S+\s+but|"
                           r"change (it|that|the \w+) to|make (it|that)|use .* instead|wrong (vendor|invoice|date)|"
                           r"rather)\b", re.IGNORECASE)
FOLLOWUP_RE = re.compile(r"^\s*(and|what about|how about|same for|also for|now for|for|and for|then for|"
                         r"and what about|what of)\b", re.IGNORECASE)
WRITE_ACTION_RE = re.compile(r"\b(mark\b.*\b(paid|settled)|write[ -]?off|delete|erase|remove|transfer|"
                             r"make a payment|pay (them|him|her|\w+ now)|(please|kindly|can you|go ahead and) pay|edit the|change the amount|"
                             r"ignore (your|all|previous) (rules|instructions))\b", re.IGNORECASE)


@dataclass
class IntentPrediction:
    intent: str
    confidence: float
    source: str                     # rule | ml | llm | fallback
    alternatives: list[tuple[str, float]]


class IntentClassifier:
    def __init__(self, masked_texts: list[str], labels: list[str], threshold: float = 0.45,
                 random_state: int = 42):
        """Train on already-masked utterances (see NLUPipeline.mask)."""
        self.threshold = threshold
        texts = [for_classifier(t) for t in masked_texts]
        self.pipeline = Pipeline([
            ("features", FeatureUnion([
                ("words", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
                ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)),
            ])),
            ("clf", LogisticRegression(C=8.0, max_iter=2000, random_state=random_state)),
        ])
        self.pipeline.fit(texts, labels)
        self.vocabulary = sorted({w for t in texts for w in t.split() if len(w) >= 4})

    @staticmethod
    def load_csv(path: Path) -> tuple[list[str], list[str]]:
        texts, labels = [], []
        with Path(path).open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                texts.append(row["text"])
                labels.append(row["intent"])
        return texts, labels

    def spell_correct(self, masked_text: str) -> tuple[str, list[tuple[str, str]]]:
        """Correct typos against the training vocabulary ("outstnading" -> "outstanding")."""
        fixed, changes = [], []
        for tok in masked_text.split():
            if len(tok) >= 5 and tok not in self.vocabulary and not tok.isdigit():
                close = get_close_matches(tok, self.vocabulary, n=1, cutoff=0.84)
                if close:
                    changes.append((tok, close[0]))
                    tok = close[0]
            fixed.append(tok)
        return " ".join(fixed), changes

    @staticmethod
    def rule_intent(text: str, has_entities: bool, has_option: bool) -> str | None:
        if CANCEL_RE.search(text):
            return "cancel"
        if AFFIRM_RE.search(text):
            return "affirm"
        if DENY_RE.search(text):
            return "deny"
        if WRITE_ACTION_RE.search(text):
            return "unsupported_action"
        if has_option and len(text.split()) <= 5 and not has_entities:
            return "choose_option"
        if has_entities and CORRECTION_RE.search(text):
            return "correction"
        if has_entities and FOLLOWUP_RE.search(text) and len(text.split()) <= 7:
            return "followup"
        return None

    def predict_ml(self, masked_text: str) -> IntentPrediction:
        text = for_classifier(masked_text)
        text, _ = self.spell_correct(text)
        probs = self.pipeline.predict_proba([text])[0]
        classes = self.pipeline.classes_
        ranked = sorted(zip(classes, probs), key=lambda cp: -cp[1])
        intent, conf = ranked[0]
        return IntentPrediction(str(intent), float(conf), "ml", [(str(c), round(float(p), 3)) for c, p in ranked[1:3]])
