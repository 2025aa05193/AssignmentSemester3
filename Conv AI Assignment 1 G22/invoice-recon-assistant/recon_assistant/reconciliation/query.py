"""Executes open-ended data questions (QuerySpec) and payment lookups against the ledger.

Owner: Member 3 (reconciliation engine).

All figures are computed here from the reconciliation result. Amounts in different
currencies are aggregated separately, never added together.
"""
from __future__ import annotations

import csv
from collections import Counter
from dataclasses import replace
from pathlib import Path
from dataclasses import dataclass, field
from datetime import date

from ..nlu.query_parser import QuerySpec
from .matcher import (AMBIGUOUS, AMOUNT_VENDOR, COMBINED, DUPLICATE, REFERENCE, REFERENCE_FUZZY,
                      REFERENCE_PARTIAL, UNMATCHED, USER_CONFIRMED, USER_REJECTED)
from .repository import Payment
from .service import InvoiceStatus, ReconciliationService

MATCHED_RULES = {REFERENCE, REFERENCE_FUZZY, REFERENCE_PARTIAL, AMOUNT_VENDOR, USER_CONFIRMED}


@dataclass(frozen=True)
class PaymentRow:
    payment: Payment
    vendor_name: str
    status: str                 # matched | unmatched | duplicate | pending_review
    rule: str
    invoices: tuple[str, ...]   # allocated invoices, or candidate invoices when pending review
    allocated: float


@dataclass
class QueryResult:
    spec: QuerySpec
    as_of: date
    rows: list = field(default_factory=list)
    measure: str = "amount"                      # amount | outstanding
    values: dict[str, float] = field(default_factory=dict)   # currency -> sum / avg / max / min
    count: int = 0
    breakdown: dict[str, int] = field(default_factory=dict)  # status -> count
    not_yet_recorded: int = 0                    # items dated after the as-of date


class QueryEngine:
    def __init__(self, service: ReconciliationService):
        self.svc = service
        self.repo = service.repo

    # ---- payments ------------------------------------------------------------
    def payment_rows(self, as_of: date, overrides=None, vendor_id: str | None = None) -> list[PaymentRow]:
        result = self.svc.run(as_of, overrides)
        rows = []
        for p in self.repo.payments_for(vendor_id):
            if p.payment_date > as_of:
                continue
            rule = result.payment_rule.get(p.payment_id, UNMATCHED)
            allocs = [a for a in result.allocations if a.payment_id == p.payment_id]
            if rule in (AMBIGUOUS, COMBINED):
                amb = result.ambiguity_for_payment(p.payment_id)
                status, invoices = "pending_review", tuple(i for g in amb.options for i in g)
            elif rule == DUPLICATE or p.payment_id in result.overpayments and rule not in MATCHED_RULES:
                status, invoices = "duplicate", ()
            elif rule in (UNMATCHED, USER_REJECTED):
                status, invoices = "unmatched", ()
            else:
                status, invoices = "matched", tuple(a.invoice_id for a in allocs)
            rows.append(PaymentRow(p, self.repo.vendor_name(p.vendor_id), status, rule, invoices,
                                   round(sum(a.amount for a in allocs), 2)))
        return rows

    def lookup_payment(self, payment_id: str, as_of: date, overrides=None) -> PaymentRow | None:
        if payment_id not in self.repo.payments:
            return None
        p = self.repo.payments[payment_id]
        if p.payment_date > as_of:
            return PaymentRow(p, self.repo.vendor_name(p.vendor_id), "after_as_of", "", (), 0.0)
        return next(r for r in self.payment_rows(as_of, overrides, p.vendor_id) if r.payment.payment_id == payment_id)

    def payments_for_invoice(self, invoice_id: str, as_of: date, overrides=None) -> dict:
        """Payments allocated to an invoice, plus candidate payments awaiting a decision."""
        status = self.svc.invoice_status(invoice_id, as_of, overrides)
        result = self.svc.run(as_of, overrides)
        allocated = [(self.repo.payments[a.payment_id], a.amount, a.rule)
                     for a in result.allocations if a.invoice_id == invoice_id]
        candidates = [self.repo.payments[a.payment_id] for a in result.ambiguities
                      if any(invoice_id in g for g in a.options)]
        later = [p for p in self.repo.payments_for(status.vendor_id)
                 if p.payment_date > as_of and invoice_id in p.reference.upper().replace(" ", "-")]
        return {"status": status, "allocated": allocated, "candidates": candidates, "later": later}

    # ---- generic queries ---------------------------------------------------------
    def run(self, spec: QuerySpec, as_of: date, overrides=None) -> QueryResult:
        res = QueryResult(spec=spec, as_of=as_of)
        vendor = None if spec.vendor in (None, "*") else spec.vendor
        if spec.target == "vendors":
            rows = self.svc.vendor_summaries(as_of, vendor, overrides)
            res.count = len(rows)
            if spec.op in ("max", "min") and rows:
                key = lambda v: getattr(v, spec.measure or "total_invoiced")  # noqa: E731
                ranked = sorted(rows, key=key, reverse=spec.op == "max")
                if len({v.currency for v in rows}) > 1:   # rank within each currency, never across
                    best = {}
                    for v in ranked:
                        best.setdefault(v.currency, v)
                    rows = list(best.values())
                else:
                    rows = ranked[:1]
                res.values = {v.currency: key(v) for v in rows}
            res.rows = rows
            return res
        if spec.target == "payments":
            rows = self.payment_rows(as_of, overrides, vendor)
            res.not_yet_recorded = sum(1 for p in self.repo.payments_for(vendor) if p.payment_date > as_of)
            rows = [r for r in rows if self._keep_payment(r, spec)]
            res.breakdown = dict(Counter(r.status for r in rows))
            amount_of, currency_of, date_of = (lambda r: r.payment.amount), (lambda r: r.payment.currency), \
                (lambda r: r.payment.payment_date)
        else:
            rows = self.svc.statuses(as_of, vendor, overrides)
            res.not_yet_recorded = sum(1 for i in self.repo.invoices_for(vendor) if i.invoice_date > as_of)
            rows = [r for r in rows if self._keep_invoice(r, spec)]
            res.breakdown = dict(Counter(r.status for r in rows))
            open_filter = any(s in spec.statuses for s in ("unpaid", "overdue", "partially_paid", "pending_review"))
            res.measure = "outstanding" if open_filter else "amount"
            amount_of = (lambda r: r.outstanding) if open_filter else (lambda r: r.amount)
            currency_of, date_of = (lambda r: r.currency), (lambda r: r.due_date if spec.date_field == "due_date"
                                                             else r.invoice_date)
        res.count = len(rows)
        by_ccy: dict[str, list[float]] = {}
        for r in rows:
            by_ccy.setdefault(currency_of(r), []).append(amount_of(r))
        if spec.op == "sum":
            res.values = {c: round(sum(v), 2) for c, v in by_ccy.items()}
        elif spec.op == "avg":
            res.values = {c: round(sum(v) / len(v), 2) for c, v in by_ccy.items()}
        elif spec.op == "first":
            pick = max if spec.sort == "date_desc" else min
            best = pick(rows, key=date_of) if rows else None
            rows = [best] if best else []
        elif spec.op in ("max", "min"):
            pick = max if spec.op == "max" else min
            best = pick(rows, key=amount_of) if rows else None
            rows = [best] if best else []
            res.values = {currency_of(best): amount_of(best)} if best else {}
        if spec.op == "first":
            res.rows = rows
            return res
        if spec.sort:
            key = amount_of if spec.sort.startswith("amount") else date_of
            rows = sorted(rows, key=key, reverse=spec.sort.endswith("desc"))
        else:
            rows = sorted(rows, key=date_of)
        res.rows = rows[: spec.limit] if spec.limit else rows
        return res

    @staticmethod
    def _in_range(d: date, spec: QuerySpec) -> bool:
        if spec.date_from and d < date.fromisoformat(spec.date_from):
            return False
        return not (spec.date_to and d > date.fromisoformat(spec.date_to))

    def _keep_invoice(self, r: InvoiceStatus, spec: QuerySpec) -> bool:
        if spec.currency and r.currency != spec.currency:
            return False
        paid_dates = [self.repo.payments[p].payment_date for p in r.payments]
        checks = {"paid": r.status == "paid", "unpaid": r.outstanding > 0, "overdue": r.days_overdue > 0,
                  "paid_late": r.status == "paid" and bool(paid_dates) and max(paid_dates) > r.due_date,
                  "no_payment": r.paid == 0 and r.outstanding > 0,
                  "partially_paid": r.paid > 0 and r.outstanding > 0, "pending_review": r.status == "pending_review"}
        if any(not checks[s] for s in spec.statuses if s in checks):
            return False
        if spec.min_amount is not None and r.amount < spec.min_amount:
            return False
        if spec.max_amount is not None and r.amount > spec.max_amount:
            return False
        if spec.date_field:
            return self._in_range(r.due_date if spec.date_field == "due_date" else r.invoice_date, spec)
        return True

    def _keep_payment(self, r: PaymentRow, spec: QuerySpec) -> bool:
        if spec.currency and r.payment.currency != spec.currency:
            return False
        if spec.statuses and r.status not in spec.statuses:
            return False
        if spec.min_amount is not None and r.payment.amount < spec.min_amount:
            return False
        if spec.max_amount is not None and r.payment.amount > spec.max_amount:
            return False
        return self._in_range(r.payment.payment_date, spec) if spec.date_field else True

    # ---- export -------------------------------------------------------------------
    def export(self, spec: QuerySpec, as_of: date, path: Path, overrides=None) -> tuple[Path, int]:
        """Write every row a list question matched (no display limit) to CSV."""
        res = self.run(replace(spec, op="list", limit=None), as_of, overrides)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if spec.target == "payments":
                w.writerow(["payment_id", "vendor_name", "payment_date", "currency", "amount", "reference",
                            "status", "rule", "invoices", "allocated"])
                for r in res.rows:
                    p = r.payment
                    w.writerow([p.payment_id, r.vendor_name, p.payment_date, p.currency, p.amount, p.reference,
                                r.status, r.rule, "|".join(r.invoices), r.allocated])
            else:
                w.writerow(["invoice_id", "vendor_name", "invoice_date", "due_date", "currency", "amount", "paid",
                            "outstanding", "status", "days_overdue", "payments"])
                for r in res.rows:
                    w.writerow([r.invoice_id, r.vendor_name, r.invoice_date, r.due_date, r.currency, r.amount,
                                r.paid, r.outstanding, r.status, r.days_overdue, "|".join(r.payments)])
        return path, len(res.rows)
