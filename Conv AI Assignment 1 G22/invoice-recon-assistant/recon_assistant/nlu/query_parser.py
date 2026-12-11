"""Semantic parser for open-ended data questions.

Owner: Member 1 (NLU).

Turns questions that are not one of the fixed tasks into a structured `QuerySpec`,
for example:

    "How many invoices are processed?"            -> count invoices
    "How many Acme invoices are overdue?"          -> count invoices, vendor=Acme, status=overdue
    "Total paid to Globex in October"              -> sum payments, vendor=Globex, Oct 2026
    "Average invoice amount"                       -> avg invoices
    "List invoices above 20k due in December"      -> list invoices, amount > 20000, due in Dec
    "Top 3 largest payments"                       -> list payments, sort by amount desc, limit 3
    "Which vendors do we have?"                    -> list vendors

The spec is executed by the reconciliation engine (reconciliation/query.py), so every
number still comes from the data, never from a language model.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

TARGET_WORDS = {
    "invoices": r"invoices?|bills?",
    "payments": r"payments?|transactions?|remittances?|transfers?",
    "vendors": r"vendors?|suppliers?|parties|counterpart(?:y|ies)",
}
STATUS_WORDS = [  # order matters: more specific phrases first
    ("paid_late", r"paid late|late payments?|paid after (?:the )?due(?: date)?|paid past (?:the )?due"),
    ("no_payment", r"(?:with )?no payments?(?: at all)?|without (?:a |any )?payments?|never paid|not paid at all|"
                   r"nothing paid|zero payments?"),
    ("partially_paid", r"part(?:ly|ially)?[- ]paid|part payments?|partial"),
    ("pending_review", r"pending (?:review|confirmation)|ambiguous|need(?:s)? (?:review|confirmation)|to review"),
    ("unpaid", r"unpaid|not (?:yet )?paid|open|outstanding|pending|unsettled"),
    ("overdue", r"overdue|late|past due"),
    ("paid", r"(?<!un)paid|settled|cleared|closed|fully paid"),
    ("unmatched", r"unmatched|unexplained|unallocated|unreconciled|without (?:an? )?invoice"),
    ("duplicate", r"duplicates?|duplicated|over[- ]?paid|overpayments?|extra|twice|double(?:[- ]paid)?|two times|paid again"),
    ("matched", r"(?<!un)matched|reconciled|allocated|linked"),
]
OP_PATTERNS = [
    ("count", r"\bhow many\b|\bcount\b|\bnumber of\b|\bno\. of\b"),
    ("avg", r"\baverage\b|\bavg\b|\bmean\b|\btypical\b"),
    ("sum", r"\btotal\b|\bsum\b|\bhow much\b|\baggregate\b|\boverall amount\b"),
    ("max", r"\b(largest|biggest|highest|maximum|max|most expensive|top)\b"),
    ("min", r"\b(smallest|lowest|minimum|min|least|cheapest)\b"),
    ("list", r"\b(list|show|display|give me|which|what are|find|get|all)\b"),
]
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
_MON = r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)"
NUM = r"(?:₹|rs\.?|inr|\$|usd|€|eur)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh|lakhs|lac|cr|crore|m|mn|million)?"
AMOUNT_FILTER = re.compile(
    r"\b(above|over|more than|greater than|exceeding|at least|min(?:imum)? of|below|under|less than|"
    r"smaller than|at most|up to|upto|max(?:imum)? of)\s+" + NUM, re.IGNORECASE)
AMOUNT_BETWEEN = re.compile(r"\bbetween\s+" + NUM + r"\s+and\s+" + NUM, re.IGNORECASE)
TOP_N = re.compile(r"\b(?:top|first|largest|biggest|smallest|last|latest|recent)\s+(\d{1,2})\b", re.IGNORECASE)
MULT = {"k": 1e3, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "cr": 1e7, "crore": 1e7,
        "m": 1e6, "mn": 1e6, "million": 1e6}


@dataclass
class QuerySpec:
    target: str = "invoices"              # invoices | payments | vendors
    op: str = "list"                      # count | sum | avg | max | min | list
    statuses: list[str] = field(default_factory=list)
    vendor: str | None = None             # vendor id, "*" or None (all)
    date_field: str | None = None         # invoice_date | due_date | payment_date
    date_from: str | None = None          # ISO dates, inclusive
    date_to: str | None = None
    min_amount: float | None = None
    max_amount: float | None = None
    currency: str | None = None           # INR | USD | EUR
    limit: int | None = None
    sort: str | None = None               # amount_desc | amount_asc | date_desc | date_asc
    measure: str | None = None            # vendors: outstanding | overdue | total_paid | total_invoiced
    as_of: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "QuerySpec":
        return cls(**d)


def _amount(num: str, mult: str | None) -> float:
    return float(num.replace(",", "")) * MULT.get((mult or "").lower(), 1)


def _month_range(month: int, year: int) -> tuple[date, date]:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def _date_range(text: str, today: date) -> tuple[date | None, date | None]:
    t = text.lower()
    m = re.search(r"\b(this|last|previous|current)\s+(month|year|quarter)\b", t)
    if m:
        which, unit = m.groups()
        if unit == "month":
            first = today.replace(day=1)
            if which in ("last", "previous"):
                first = (first - timedelta(days=1)).replace(day=1)
            return _month_range(first.month, first.year)
        if unit == "year":
            y = today.year - (1 if which in ("last", "previous") else 0)
            return date(y, 1, 1), date(y, 12, 31)
        q = (today.month - 1) // 3 - (1 if which in ("last", "previous") else 0)
        y = today.year + (q // 4 if q >= 0 else -1)
        q %= 4
        return date(y, 3 * q + 1, 1), _month_range(3 * q + 3, y)[1]
    m = re.search(rf"\b(?:between|from)\s+{_MON}(?:\s+(\d{{4}}))?\s+(?:and|to|-)\s+{_MON}(?:\s+(\d{{4}}))?", t)
    if m:
        m1, y1, m2, y2 = m.groups()
        start = _month_range(MONTHS[m1], int(y1 or y2 or today.year))[0]
        return start, _month_range(MONTHS[m2], int(y2 or y1 or today.year))[1]
    m = re.search(rf"\b(?:in|during|for|of|within)\s+{_MON}\b(?:\s+(\d{{4}}))?(?!\s*\d)", t)
    if m:
        return _month_range(MONTHS[m.group(1)], int(m.group(2) or today.year))
    m = re.search(rf"\b(after|since|from|before|until|till|by)\s+(\d{{1,2}})\s*(?:st|nd|rd|th)?\s+{_MON}(?:\s+(\d{{4}}))?", t)
    if m:
        word, day, mon, year = m.groups()
        try:
            d0 = date(int(year or today.year), MONTHS[mon], int(day))
        except ValueError:
            return None, None
        return (d0, None) if word in ("after", "since", "from") else (None, d0)
    m = re.search(r"\b(?:in|during)\s+(20\d\d)\b", t)
    if m:
        y = int(m.group(1))
        return date(y, 1, 1), date(y, 12, 31)
    return None, None


SUMMARY_RE = re.compile(r"\b(summar(?:y|ise|ize)|overview|dashboard|snapshot|big picture|state of (?:the )?"
                        r"(?:ledger|books|accounts)|status of (?:the )?(?:ledger|books|accounts))\b", re.IGNORECASE)


def detect_target(text: str) -> str | None:
    found = [(m.start(), name) for name, pat in TARGET_WORDS.items()
             for m in [re.search(rf"\b(?:{pat})\b", text, re.IGNORECASE)] if m]
    if not found:
        return None
    # "invoices paid by vendor payment" - the first noun is the thing being asked about
    return sorted(found)[0][1]


def looks_like_query(text: str) -> bool:
    """True when a sentence asks for data even if no task intent matched."""
    t = text.lower()
    return bool(detect_target(t)) and bool(
        re.search(r"\b(how many|count|number of|total|sum|average|avg|mean|largest|biggest|highest|smallest|"
                  r"lowest|top \d|list|show|which|what|find|above|below|over|under|more than|less than|"
                  r"between|in (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))", t))


def parse_query(text: str, today: date, vendor: str | None = None, as_of: date | None = None) -> QuerySpec:
    t = text.lower()
    spec = QuerySpec(vendor=vendor, as_of=as_of.isoformat() if as_of else None)
    if SUMMARY_RE.search(t) and not detect_target(t):
        spec.target, spec.op = "vendors", "list"
        return spec
    target = detect_target(t)
    # "Which vendor do we owe the most?" ranks vendors; "did we pay X twice?" is about payments.
    if target == "vendors" and re.search(r"\b(most|least|highest|lowest|largest|biggest|smallest|top)\b", t):
        spec.target = "vendors"
        spec.op = "min" if re.search(r"\b(least|lowest|smallest)\b", t) else "max"
        spec.measure = ("overdue" if "overdue" in t else "outstanding" if re.search(r"\b(owe|outstanding|unpaid|due)\b", t)
                        else "total_paid" if re.search(r"\bpaid\b", t) else "total_invoiced")
        return spec
    spec.target = target or (
        "payments" if re.search(r"\b(paid to|we paid|did we pay|have we paid|we pay|spent|disbursed|remitted|twice|double)\b", t)
        else "invoices")

    # Operation: count/avg/sum/max/min beat "list"; "how much ... paid" is a sum.
    for op, pat in OP_PATTERNS:
        if re.search(pat, t):
            spec.op = op
            break
    if spec.op == "max" and re.search(r"\btop\s+\d", t):
        spec.op = "list"
        spec.sort = "amount_desc"
    if spec.target == "vendors" and spec.op not in ("count",):
        spec.op = "list"

    # Status filters (word boundaries, specific phrases first, no double counting).
    used = t
    for status, pat in STATUS_WORDS:
        if re.search(rf"\b(?:{pat})\b", used):
            spec.statuses.append(status)
            used = re.sub(rf"\b(?:{pat})\b", " ", used)
    if spec.target == "invoices":
        spec.statuses = [s for s in spec.statuses if s not in ("matched", "unmatched", "duplicate")]
        if "paid_late" in spec.statuses:
            spec.statuses = [s for s in spec.statuses if s not in ("paid", "overdue")]
        if "no_payment" in spec.statuses:
            spec.statuses = [s for s in spec.statuses if s not in ("paid", "unpaid")]
        if "overdue" in spec.statuses and "unpaid" in spec.statuses:
            spec.statuses.remove("unpaid")          # "overdue and unpaid" -> overdue
    elif spec.target == "payments":
        mapping = {"paid": None, "unpaid": "unmatched", "partially_paid": "matched", "overdue": None,
                   "pending_review": "pending_review", "paid_late": None, "no_payment": None}
        spec.statuses = sorted({mapping.get(s, s) for s in spec.statuses} - {None})
    else:
        spec.statuses = []

    # Amount filters.
    m = AMOUNT_BETWEEN.search(t)
    if m:
        a, b = _amount(m.group(1), m.group(2)), _amount(m.group(3), m.group(4))
        spec.min_amount, spec.max_amount = min(a, b), max(a, b)
    else:
        for m in AMOUNT_FILTER.finditer(t):
            word, num, mult = m.group(1).lower(), m.group(2), m.group(3)
            value = _amount(num, mult)
            if word in ("above", "over", "more than", "greater than", "exceeding", "at least") or \
                    word.startswith("min"):
                spec.min_amount = value
            else:
                spec.max_amount = value

    # Dates: "due in December" filters the due date; payments filter the payment date.
    start, end = _date_range(t, today)
    if start or end:
        spec.date_from = start.isoformat() if start else None
        spec.date_to = end.isoformat() if end else None
        if spec.target == "payments":
            spec.date_field = "payment_date"
        elif re.search(r"\bdue\b", t):
            spec.date_field = "due_date"
        else:
            spec.date_field = "invoice_date"

    # Currency filter: "in EUR", "dollar payments", "€" amounts.
    m = re.search(r"(₹|\$|€)|\b(inr|rupees?|rs|usd|dollars?|eur|euros?)\b", t)
    if m:
        tok = (m.group(1) or m.group(2)).lower()
        spec.currency = {"₹": "INR", "inr": "INR", "rupee": "INR", "rupees": "INR", "rs": "INR", "$": "USD",
                         "usd": "USD", "dollar": "USD", "dollars": "USD", "€": "EUR", "eur": "EUR", "euro": "EUR",
                         "euros": "EUR"}[tok]

    # Ranking.
    m = TOP_N.search(t)
    if m:
        spec.limit = int(m.group(1))
    if re.search(r"\b(largest|biggest|highest|top|most expensive)\b", t):
        spec.sort = "amount_desc"
    elif re.search(r"\b(smallest|lowest|cheapest|least)\b", t):
        spec.sort = "amount_asc"
    elif re.search(r"\b(latest|recent|newest|last(?!\s+(?:month|week|year|quarter)))\b", t):
        spec.sort = "date_desc"
    elif re.search(r"\b(oldest|earliest|first)\b", t):
        spec.sort = "date_asc"
    if spec.op in ("max", "min") and spec.limit:
        spec.op = "list"
    if not spec.limit and re.search(r"\b(oldest|earliest|newest|latest|most recent)\b", t) and spec.op in ("list", "max", "min"):
        spec.op = "first"                      # the single oldest / newest item
    return spec
