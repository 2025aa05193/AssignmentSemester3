"""Deterministic invoice-to-payment matching engine.

Owner: Member 3 (reconciliation engine).

Design decision: every number the assistant reports comes from this module, never
from a language model. Matching is rule-based and explainable: each allocation
records the rule that produced it, so the user (and an auditor) can see *why* a
payment was linked to an invoice.

Rules, applied to each payment in date order (earliest first):

0. User override   - a match the user confirmed or entered in the conversation.
1. Reference       - the payment reference contains an invoice id of the same
                     vendor and currency ("INV-1012", "INV1012", "inv 1012"). If the
                     amounts differ by a small amount within the tolerance (e.g. a
                     bank fee) the match is labelled fuzzy; if the payment is smaller
                     than the open balance it is a part payment; if the invoice is
                     already settled the payment is a duplicate.
2. Amount + vendor - exactly one open invoice of the same vendor and currency, dated on or
                     before the payment, has an open balance equal to the payment
                     (within the tolerance). Several such invoices -> ambiguous,
                     the user must choose.
3. Combined        - exactly one set of 2-3 open invoices sums to the payment.
                     This is proposed to the user for confirmation, never applied
                     silently.
4. Otherwise the payment is unmatched and flagged for review.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations

from .repository import Invoice, Payment, Repository

INVOICE_REF_RE = re.compile(r"\binv(?:oice)?[\s\-#:_]*0*(\d{4})\b", re.IGNORECASE)

# Rule names used across the system (also used in the answer key).
REFERENCE = "reference"
REFERENCE_PARTIAL = "reference_partial"
REFERENCE_FUZZY = "reference_fuzzy"
AMOUNT_VENDOR = "amount_vendor"
USER_CONFIRMED = "user_confirmed"
DUPLICATE = "duplicate_payment"
AMBIGUOUS = "ambiguous"
COMBINED = "combined_needs_confirmation"
UNMATCHED = "unmatched"
USER_REJECTED = "user_rejected"


@dataclass(frozen=True)
class Allocation:
    payment_id: str
    invoice_id: str
    amount: float
    rule: str
    confidence: float


@dataclass(frozen=True)
class Ambiguity:
    """A payment the engine could not match on its own.

    `options` is a list of candidate invoice groups; each group is a tuple of
    invoice ids (a single invoice, or several for a combined payment).
    """
    payment_id: str
    vendor_id: str
    amount: float
    kind: str               # AMBIGUOUS | COMBINED
    options: tuple[tuple[str, ...], ...]


@dataclass
class ReconResult:
    as_of: date
    allocations: list[Allocation] = field(default_factory=list)
    ambiguities: list[Ambiguity] = field(default_factory=list)
    unmatched: list[str] = field(default_factory=list)        # payment ids with no candidate
    rejected: list[str] = field(default_factory=list)         # user said "none of these"
    overpayments: dict[str, float] = field(default_factory=dict)  # payment id -> unallocated amount
    payment_rule: dict[str, str] = field(default_factory=dict)    # payment id -> rule
    open_balance: dict[str, float] = field(default_factory=dict)  # invoice id -> amount still due

    def paid_amount(self, invoice_id: str) -> float:
        return round(sum(a.amount for a in self.allocations if a.invoice_id == invoice_id), 2)

    def allocations_for_invoice(self, invoice_id: str) -> list[Allocation]:
        return [a for a in self.allocations if a.invoice_id == invoice_id]

    def ambiguity_for_payment(self, payment_id: str) -> Ambiguity | None:
        return next((a for a in self.ambiguities if a.payment_id == payment_id), None)

    def invoices_pending_review(self) -> set[str]:
        return {inv for amb in self.ambiguities for group in amb.options for inv in group}


def invoice_ids_in_reference(reference: str) -> list[str]:
    return [f"INV-{m}" for m in INVOICE_REF_RE.findall(reference or "")]


class Matcher:
    def __init__(self, repo: Repository, tolerance: float = 1.0, max_combo: int = 3):
        self.repo = repo
        self.tolerance = tolerance
        self.max_combo = max_combo

    def reconcile(self, as_of: date, overrides: dict[str, tuple[str, ...]] | None = None) -> ReconResult:
        overrides = overrides or {}
        result = ReconResult(as_of=as_of)
        invoices = [i for i in self.repo.invoices.values() if i.invoice_date <= as_of]
        inv_by_id = {i.invoice_id: i for i in invoices}
        open_bal: dict[str, float] = {i.invoice_id: i.amount for i in invoices}
        payments = [p for p in self.repo.payments_for() if p.payment_date <= as_of]

        # Overrides are applied first so that user decisions take the invoices
        # they name before automatic rules look at the remaining open balances.
        ordered = sorted(payments, key=lambda p: (p.payment_id not in overrides, p.payment_date, p.payment_id))
        for pay in ordered:
            if pay.payment_id in overrides:
                self._apply_override(pay, overrides[pay.payment_id], inv_by_id, open_bal, result)
                continue
            if self._apply_reference(pay, inv_by_id, open_bal, result):
                continue
            self._apply_amount_rules(pay, invoices, open_bal, result)
        result.open_balance = open_bal
        return result

    # ---- rule implementations ---------------------------------------------
    def _allocate(self, pay: Payment, invoice_ids, open_bal, result, rule, confidence) -> None:
        remaining = pay.amount
        for inv_id in invoice_ids:
            if remaining <= 0:
                break
            take = min(remaining, open_bal.get(inv_id, 0.0))
            if take <= 0:
                continue
            # Close an invoice when only a rounding difference is left.
            if open_bal[inv_id] - take <= self.tolerance and remaining - take <= self.tolerance:
                take = remaining
            open_bal[inv_id] = round(max(open_bal[inv_id] - take, 0.0), 2)
            if open_bal[inv_id] <= self.tolerance:
                open_bal[inv_id] = 0.0
            remaining = round(remaining - take, 2)
            result.allocations.append(Allocation(pay.payment_id, inv_id, round(take, 2), rule, confidence))
        if remaining > self.tolerance:
            result.overpayments[pay.payment_id] = remaining
        result.payment_rule[pay.payment_id] = rule

    def _apply_override(self, pay, invoice_ids, inv_by_id, open_bal, result) -> None:
        if not invoice_ids:                       # user rejected all candidates
            result.rejected.append(pay.payment_id)
            result.payment_rule[pay.payment_id] = USER_REJECTED
            return
        valid = [i for i in invoice_ids if i in inv_by_id and inv_by_id[i].vendor_id == pay.vendor_id]
        self._allocate(pay, valid, open_bal, result, USER_CONFIRMED, 1.0)

    def _apply_reference(self, pay, inv_by_id, open_bal, result) -> bool:
        refs = [i for i in invoice_ids_in_reference(pay.reference)
                if i in inv_by_id and inv_by_id[i].vendor_id == pay.vendor_id
                and inv_by_id[i].currency == pay.currency]
        if not refs:
            return False
        if all(open_bal[i] <= self.tolerance for i in refs):
            # Every referenced invoice is already settled: likely a duplicate.
            result.overpayments[pay.payment_id] = pay.amount
            result.payment_rule[pay.payment_id] = DUPLICATE
            return True
        total_open = sum(open_bal[i] for i in refs)
        if pay.amount < total_open - self.tolerance:
            rule, confidence = REFERENCE_PARTIAL, 1.0
        elif abs(pay.amount - total_open) > 0.005:
            rule, confidence = REFERENCE_FUZZY, 0.95    # small difference, e.g. a bank fee
        else:
            rule, confidence = REFERENCE, 1.0
        self._allocate(pay, refs, open_bal, result, rule, confidence)
        return True

    def _apply_amount_rules(self, pay, invoices: list[Invoice], open_bal, result) -> None:
        candidates = [i for i in invoices
                      if i.vendor_id == pay.vendor_id and i.currency == pay.currency
                      and i.invoice_date <= pay.payment_date
                      and open_bal[i.invoice_id] > self.tolerance]
        singles = [i.invoice_id for i in candidates if abs(open_bal[i.invoice_id] - pay.amount) <= self.tolerance]
        if len(singles) == 1:
            self._allocate(pay, singles, open_bal, result, AMOUNT_VENDOR, 0.9)
            return
        if len(singles) > 1:
            self._ambiguous(pay, AMBIGUOUS, [(s,) for s in singles], result)
            return
        combos = []
        ids = [i.invoice_id for i in candidates]
        for size in range(2, self.max_combo + 1):
            for combo in combinations(ids, size):
                if abs(sum(open_bal[c] for c in combo) - pay.amount) <= self.tolerance:
                    combos.append(combo)
        if len(combos) == 1:
            self._ambiguous(pay, COMBINED, combos, result)
        elif len(combos) > 1:
            self._ambiguous(pay, AMBIGUOUS, combos, result)
        else:
            result.unmatched.append(pay.payment_id)
            result.payment_rule[pay.payment_id] = UNMATCHED

    @staticmethod
    def _ambiguous(pay: Payment, kind: str, options, result: ReconResult) -> None:
        result.ambiguities.append(Ambiguity(pay.payment_id, pay.vendor_id, pay.amount, kind, tuple(options)))
        result.payment_rule[pay.payment_id] = kind
