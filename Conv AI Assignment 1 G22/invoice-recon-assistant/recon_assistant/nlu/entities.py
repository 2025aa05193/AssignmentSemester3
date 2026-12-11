"""Rule-based entity extraction: invoice / payment ids, vendors, dates, amounts, options.

Owner: Member 1 (NLU).

Why rules instead of a trained NER model: the entities in this domain have a
fixed shape (INV-dddd, PAY-dddd, a closed list of vendors, dates and amounts),
so regular expressions plus fuzzy matching are more accurate, need no labelled
data and are fully explainable. Each extracted value records whether it was
negated ("not INV-1002") so that corrections pick the right value.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from difflib import SequenceMatcher

ALL_VENDORS = "*"

INVOICE_RE = re.compile(r"\binv(?:oice)?[\s\-#:_]*(?:no\.?\s*|number\s*)?(\d{4})\b", re.IGNORECASE)
PAYMENT_RE = re.compile(r"\b(?:pay(?:ment)?|pmt)[\s\-#:_]*(?:no\.?\s*|number\s*|id\s*)?(\d{4})\b", re.IGNORECASE)
NEGATION_RE = re.compile(r"\b(not|no|isn't|instead of|rather than|wrong)\b[\s\w,'-]{0,12}$", re.IGNORECASE)
ALL_VENDOR_RE = re.compile(r"\b(all vendors|all suppliers|every vendor|each vendor|across vendors|"
                           r"all of them|overall|everyone|everything|all accounts|whole ledger|in total|"
                           r"total pending across vendors|across all)\b", re.IGNORECASE)

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
DATE_DMY = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})\b")
DATE_D_MON = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MON}\.?,?(?:\s+(\d{{4}}))?\b", re.IGNORECASE)
DATE_MON_D = re.compile(rf"\b{_MON}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.IGNORECASE)
DATE_END_OF = re.compile(rf"\bend of\s+(?:the\s+)?(last month|this month|{_MON})(?:\s+(\d{{4}}))?\b", re.IGNORECASE)
DATE_REL = re.compile(r"\b(today|yesterday|now|month end)\b", re.IGNORECASE)

AMOUNT_RE = re.compile(
    r"(?:(?P<neg1>-)?(?:₹|rs\.?|inr)\s*(?P<neg2>-)?(?P<a1>\d[\d,]*(?:\.\d+)?)(?P<k1>\s*k\b)?)"
    r"|(?:(?P<neg3>-)?(?P<a2>\d[\d,]*(?:\.\d+)?)(?P<k2>k)?\s*(?:₹|rs\b|inr\b|rupees\b))"
    r"|(?:(?P<neg4>-)?(?P<a3>\d+(?:\.\d+)?)k\b)",
    re.IGNORECASE)

ORDINALS = {"first": 1, "1st": 1, "one": 1, "second": 2, "2nd": 2, "two": 2, "third": 3, "3rd": 3,
            "three": 3, "fourth": 4, "4th": 4, "last": -1}
OPTION_RE = re.compile(r"\b(?:option|choice|number|no\.?|#)\s*(\d)\b|^\s*#?(\d)\s*[.)]?\s*$", re.IGNORECASE)
ORDINAL_RE = re.compile(r"\b(first|second|third|fourth|last(?!\s+(?:month|week|year))|1st|2nd|3rd|4th)\b(?:\s+(?:one|option|invoice))?",
                        re.IGNORECASE)

STOPWORDS = {"the", "for", "and", "what", "show", "with", "about", "from", "invoice", "invoices", "payment",
             "payments", "status", "balance", "outstanding", "overdue", "please", "reconcile", "match",
             "much", "owe", "total", "this", "that", "them", "list", "which", "account", "vendor",
             "supplier", "date", "today", "report", "export", "pending", "matches", "unpaid", "instead",
             "meant", "sorry", "actually", "change", "ledger", "invoice", "paid", "amount", "late", "past"}


@dataclass
class Value:
    value: object
    raw: str
    start: int
    negated: bool = False


@dataclass
class Entities:
    invoice_ids: list[Value] = field(default_factory=list)
    payment_ids: list[Value] = field(default_factory=list)
    vendors: list[Value] = field(default_factory=list)            # vendor_id or ALL_VENDORS
    vendor_candidates: list[str] = field(default_factory=list)    # set when the vendor is unclear
    dates: list[Value] = field(default_factory=list)
    invalid_dates: list[str] = field(default_factory=list)
    amounts: list[Value] = field(default_factory=list)
    option: int | None = None

    def first(self, name: str):
        """Preferred value of a slot: the last non-negated mention, else the last mention."""
        values = getattr(self, name)
        if not values:
            return None
        positive = [v for v in values if not v.negated]
        return (positive or values)[-1].value

    def as_dict(self) -> dict:
        def vals(items):
            return [{"value": str(v.value), "raw": v.raw, "negated": v.negated} for v in items]
        return {"invoice_ids": vals(self.invoice_ids), "payment_ids": vals(self.payment_ids),
                "vendors": vals(self.vendors), "vendor_candidates": self.vendor_candidates,
                "dates": vals(self.dates), "invalid_dates": self.invalid_dates,
                "amounts": vals(self.amounts), "option": self.option}

    def has_slot_values(self) -> bool:
        return any([self.invoice_ids, self.payment_ids, self.vendors, self.dates, self.amounts,
                    self.vendor_candidates, self.invalid_dates])


class VendorLexicon:
    """Fuzzy vendor matcher built from the vendor table's names and aliases."""

    def __init__(self, vendors: dict[str, tuple[str, tuple[str, ...]]], threshold: float = 0.82):
        # vendors: vendor_id -> (name, aliases)
        self.threshold = threshold
        self.terms: list[tuple[str, str]] = []
        for vid, (name, aliases) in vendors.items():
            for term in {name.lower(), *aliases}:
                self.terms.append((term, vid))

    def match(self, text: str) -> tuple[list[Value], list[str]]:
        tokens = [(m.group(0).lower(), m.start()) for m in re.finditer(r"[A-Za-z][A-Za-z&.]+", text)]
        exact_terms = {t for t, _ in self.terms}
        best: dict[str, tuple[float, str, int]] = {}
        covered: set[int] = set()            # token indices already used by a longer match
        for n in (3, 2, 1):
            for i in range(len(tokens) - n + 1):
                idx = set(range(i, i + n))
                if idx & covered:
                    continue
                gram_tokens = tokens[i:i + n]
                gram = " ".join(t for t, _ in gram_tokens)
                exact = gram in exact_terms   # an exact alias may contain stopwords ("vendor payment")
                if not exact and any(t in STOPWORDS or len(t) < 4 for t, _ in gram_tokens):
                    continue
                matched = False
                for term, vid in self.terms:
                    if term.count(" ") + 1 != n:
                        continue
                    score = SequenceMatcher(None, gram, term).ratio()
                    if score >= self.threshold:
                        matched = True
                        if score > best.get(vid, (0, "", 0))[0]:
                            best[vid] = (score, gram, gram_tokens[0][1])
                if matched and n > 1:
                    covered |= idx
        if not best:
            return [], []
        ranked = sorted(best.items(), key=lambda kv: -kv[1][0])
        top_vid, (top_score, raw, start) = ranked[0]
        rivals = [vid for vid, (s, _, st) in ranked[1:] if top_score - s < 0.04 and st == start]
        # Unclear when a near-equal rival exists, unless the top match is exact and the rivals are not.
        if rivals and (top_score < 0.99 or any(best[r][0] >= 0.99 for r in rivals)):
            return [], [top_vid, *rivals]
        # Keep one value per distinct mention position (e.g. "not Initech but Initrode").
        values, seen_pos = [], set()
        for vid, (score, raw, start) in sorted(ranked, key=lambda kv: kv[1][2]):
            if start in seen_pos:
                continue
            seen_pos.add(start)
            values.append(Value(vid, raw, start))
        return values, []


def _negated(text: str, start: int) -> bool:
    return bool(NEGATION_RE.search(text[max(0, start - 20):start]))


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _month_end(y: int, m: int) -> date:
    return date(y, m, calendar.monthrange(y, m)[1])


def extract_dates(text: str, today: date) -> tuple[list[Value], list[str]]:
    found: list[Value] = []
    invalid: list[str] = []
    spans: list[tuple[int, int]] = []

    def add(d: date | None, m: re.Match) -> None:
        if any(s <= m.start() < e for s, e in spans):
            return
        spans.append((m.start(), m.end()))
        if d is None:
            invalid.append(m.group(0))
        else:
            found.append(Value(d, m.group(0), m.start(), _negated(text, m.start())))

    for m in DATE_ISO.finditer(text):
        add(_safe_date(int(m[1]), int(m[2]), int(m[3])), m)
    for m in DATE_DMY.finditer(text):
        y = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        add(_safe_date(y, int(m[2]), int(m[1])), m)        # Indian convention: day/month/year
    for m in DATE_D_MON.finditer(text):
        add(_safe_date(int(m[3] or today.year), MONTHS[m[2].lower().rstrip('.')], int(m[1])), m)
    for m in DATE_MON_D.finditer(text):
        add(_safe_date(int(m[3] or today.year), MONTHS[m[1].lower().rstrip('.')], int(m[2])), m)
    for m in DATE_END_OF.finditer(text):
        what = m[1].lower()
        if what == "last month":
            d = today.replace(day=1) - timedelta(days=1)
        elif what == "this month":
            d = _month_end(today.year, today.month)
        else:
            d = _month_end(int(m[3] or today.year), MONTHS[what.rstrip(".")])
        add(d, m)
    for m in DATE_REL.finditer(text):
        word = m[1].lower()
        d = today - timedelta(days=1) if word == "yesterday" else (
            _month_end(today.year, today.month) if word == "month end" else today)
        add(d, m)
    found.sort(key=lambda v: v.start)
    return found, invalid


def extract_amounts(text: str) -> list[Value]:
    out = []
    for m in AMOUNT_RE.finditer(text):
        raw_num = m.group("a1") or m.group("a2") or m.group("a3")
        k = bool(m.group("k1") or m.group("k2") or m.group("a3"))
        neg = any(m.group(g) for g in ("neg1", "neg2", "neg3", "neg4"))
        value = float(raw_num.replace(",", "")) * (1000 if k else 1)
        out.append(Value(-value if neg else value, m.group(0).strip(), m.start()))
    return out


def extract_option(text: str) -> int | None:
    m = OPTION_RE.search(text)
    if m:
        return int(m.group(1) or m.group(2))
    m = ORDINAL_RE.search(text)
    if m:
        return ORDINALS[m.group(1).lower()]
    return None


def extract(text: str, lexicon: VendorLexicon, today: date) -> Entities:
    ents = Entities()
    for m in INVOICE_RE.finditer(text):
        ents.invoice_ids.append(Value(f"INV-{m[1]}", m.group(0), m.start(), _negated(text, m.start())))
    for m in PAYMENT_RE.finditer(text):
        ents.payment_ids.append(Value(f"PAY-{m[1]}", m.group(0), m.start(), _negated(text, m.start())))
    # Remove ids before looking for dates/amounts so "INV-1012" is never read as an amount.
    masked = PAYMENT_RE.sub(lambda m: " " * len(m.group(0)), INVOICE_RE.sub(lambda m: " " * len(m.group(0)), text))
    ents.dates, ents.invalid_dates = extract_dates(masked, today)
    date_masked = masked
    for v in ents.dates:
        date_masked = date_masked[:v.start] + " " * len(v.raw) + date_masked[v.start + len(v.raw):]
    for raw in ents.invalid_dates:
        date_masked = date_masked.replace(raw, " " * len(raw))
    ents.amounts = extract_amounts(date_masked)
    if ALL_VENDOR_RE.search(text):
        m = ALL_VENDOR_RE.search(text)
        ents.vendors.append(Value(ALL_VENDORS, m.group(0), m.start()))
    vendors, candidates = lexicon.match(masked)
    for v in vendors:
        v.negated = _negated(text, v.start)
    ents.vendors.extend(vendors)
    ents.vendors.sort(key=lambda v: v.start)
    ents.vendor_candidates = candidates
    ents.option = extract_option(text)
    return ents
