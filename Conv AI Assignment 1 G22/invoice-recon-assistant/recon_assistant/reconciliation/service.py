"""Reconciliation service: the backend API the dialogue manager calls.

Owner: Member 3 (reconciliation engine).

It wraps the repository and the matcher, caches results per (as-of date,
overrides), computes invoice statuses and balances, and validates user-entered
matches before they are accepted.
"""
from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from .matcher import COMBINED, Matcher, ReconResult
from .repository import Repository


@dataclass(frozen=True)
class InvoiceStatus:
    invoice_id: str
    vendor_id: str
    vendor_name: str
    description: str
    invoice_date: date
    due_date: date
    amount: float
    paid: float
    outstanding: float
    status: str             # paid | partially_paid | open | overdue | pending_review | not_issued
    days_overdue: int
    payments: tuple[str, ...]
    rules: tuple[str, ...]
    currency: str = "INR"


@dataclass(frozen=True)
class VendorSummary:
    vendor_id: str
    vendor_name: str
    invoice_count: int
    total_invoiced: float
    total_paid: float
    outstanding: float
    overdue: float
    pending_review: int
    currency: str = "INR"


class ValidationError(ValueError):
    """A user request that cannot be applied (unknown id, wrong vendor, ...)."""


class ReconciliationService:
    def __init__(self, repo: Repository, tolerance: float = 1.0):
        self.repo = repo
        self.tolerance = tolerance
        self.matcher = Matcher(repo, tolerance)
        self._cache: dict[tuple, ReconResult] = {}

    # ---- core ---------------------------------------------------------------
    def run(self, as_of: date, overrides: dict[str, tuple[str, ...]] | None = None) -> ReconResult:
        key = (as_of, tuple(sorted((overrides or {}).items())))
        if key not in self._cache:
            self._cache[key] = self.matcher.reconcile(as_of, overrides)
        return self._cache[key]

    def invoice_status(self, invoice_id: str, as_of: date, overrides=None) -> InvoiceStatus:
        if invoice_id not in self.repo.invoices:
            raise ValidationError(f"unknown_invoice:{invoice_id}")
        result = self.run(as_of, overrides)
        return self._status(invoice_id, result)

    def _status(self, invoice_id: str, result: ReconResult) -> InvoiceStatus:
        inv = self.repo.invoices[invoice_id]
        allocs = result.allocations_for_invoice(invoice_id)
        if inv.invoice_date > result.as_of:
            paid, outstanding, status, days = 0.0, 0.0, "not_issued", 0
        else:
            paid = result.paid_amount(invoice_id)
            outstanding = round(result.open_balance.get(invoice_id, inv.amount), 2)
            days = max((result.as_of - inv.due_date).days, 0) if outstanding > 0 else 0
            if outstanding <= 0:
                status = "paid"
            elif invoice_id in result.invoices_pending_review():
                status = "pending_review"
            elif days > 0:
                status = "overdue"
            elif paid > 0:
                status = "partially_paid"
            else:
                status = "open"
        return InvoiceStatus(
            inv.invoice_id, inv.vendor_id, self.repo.vendor_name(inv.vendor_id), inv.description,
            inv.invoice_date, inv.due_date, inv.amount, paid, outstanding, status, days,
            tuple(a.payment_id for a in allocs), tuple(sorted({a.rule for a in allocs})), inv.currency)

    def statuses(self, as_of: date, vendor_id: str | None = None, overrides=None) -> list[InvoiceStatus]:
        result = self.run(as_of, overrides)
        return [self._status(i.invoice_id, result) for i in self.repo.invoices_for(vendor_id)
                if i.invoice_date <= as_of]

    def outstanding(self, as_of: date, vendor_id: str | None = None, overrides=None,
                    overdue_only: bool = False) -> list[InvoiceStatus]:
        rows = [s for s in self.statuses(as_of, vendor_id, overrides) if s.outstanding > 0]
        if overdue_only:
            rows = [s for s in rows if s.days_overdue > 0]
        return sorted(rows, key=lambda s: (-s.days_overdue, s.due_date))

    def vendor_summaries(self, as_of: date, vendor_id: str | None = None, overrides=None) -> list[VendorSummary]:
        out = []
        vendor_ids = [vendor_id] if vendor_id else sorted(self.repo.vendors)
        for vid in vendor_ids:
            rows = self.statuses(as_of, vid, overrides)
            currencies = {r.currency for r in rows} or {"INR"}
            out.append(VendorSummary(
                vid, self.repo.vendor_name(vid), len(rows),
                round(sum(r.amount for r in rows), 2), round(sum(r.paid for r in rows), 2),
                round(sum(r.outstanding for r in rows), 2),
                round(sum(r.outstanding for r in rows if r.days_overdue > 0), 2),
                sum(1 for r in rows if r.status == "pending_review"),
                currencies.pop() if len(currencies) == 1 else "MIXED"))
        return out

    def payment_issues(self, as_of: date, vendor_id: str | None = None, overrides=None) -> dict:
        """Payments that need a person: ambiguous, unmatched, rejected or over-paid."""
        r = self.run(as_of, overrides)
        keep = (lambda pid: vendor_id is None or self.repo.payments[pid].vendor_id == vendor_id)
        return {
            "ambiguous": [a for a in r.ambiguities if vendor_id is None or a.vendor_id == vendor_id],
            "unmatched": [p for p in r.unmatched if keep(p)],
            "rejected": [p for p in r.rejected if keep(p)],
            "overpayments": {p: amt for p, amt in r.overpayments.items() if keep(p)},
        }

    # ---- validation for user-driven changes --------------------------------
    def validate_manual_match(self, payment_id: str, invoice_ids: tuple[str, ...], as_of: date,
                              overrides=None) -> None:
        if payment_id not in self.repo.payments:
            raise ValidationError(f"unknown_payment:{payment_id}")
        pay = self.repo.payments[payment_id]
        if pay.payment_date > as_of:
            raise ValidationError(f"payment_after_as_of:{payment_id}")
        for inv_id in invoice_ids:
            if inv_id not in self.repo.invoices:
                raise ValidationError(f"unknown_invoice:{inv_id}")
            if self.repo.invoices[inv_id].vendor_id != pay.vendor_id:
                raise ValidationError(f"vendor_mismatch:{payment_id}:{inv_id}")
        # Invoices must still be open once this payment's own current allocation is removed.
        others = {k: v for k, v in (overrides or {}).items() if k != payment_id}
        probe = self.run(as_of, {**others, payment_id: ()})
        for inv_id in invoice_ids:
            if probe.open_balance.get(inv_id, 0) <= self.tolerance:
                raise ValidationError(f"invoice_already_settled:{inv_id}")

    def is_combined(self, payment_id: str, as_of: date, overrides=None) -> bool:
        amb = self.run(as_of, overrides).ambiguity_for_payment(payment_id)
        return bool(amb and amb.kind == COMBINED)

    # ---- export ---------------------------------------------------------------
    def export_csv(self, path: Path, as_of: date, vendor_id: str | None = None, overrides=None) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.statuses(as_of, vendor_id, overrides)
        with path.open("w", newline="", encoding="utf-8") as fh:
            fields = ["invoice_id", "vendor_name", "invoice_date", "due_date", "currency", "amount", "paid",
                      "outstanding", "status", "days_overdue", "payments", "rules"]
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for r in rows:
                d = asdict(r)
                d["payments"] = "|".join(r.payments)
                d["rules"] = "|".join(r.rules)
                writer.writerow({k: d[k] for k in fields})
        return path
