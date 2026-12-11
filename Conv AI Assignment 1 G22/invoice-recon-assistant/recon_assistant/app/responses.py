"""Response generation: turns dialogue acts into Markdown replies.

Owner: Member 4 (application layer).

Template-based generation is used on purpose: every figure in a reply is copied
from the reconciliation result, so the assistant cannot state a balance that the
engine did not compute. Templates also make replies consistent and testable.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from ..dialogue.manager import Act
from ..reconciliation.matcher import (AMOUNT_VENDOR, DUPLICATE, REFERENCE, REFERENCE_FUZZY,
                                      REFERENCE_PARTIAL, USER_CONFIRMED)

STATUS_LABEL = {"paid": "Paid", "partially_paid": "Part-paid", "open": "Open (not yet due)",
                "overdue": "Overdue", "pending_review": "Pending your review", "not_issued": "Not issued yet"}
RULE_LABEL = {REFERENCE: "payment reference quotes the invoice number",
              REFERENCE_PARTIAL: "part payment quoting the invoice number",
              REFERENCE_FUZZY: "reference matches, small amount difference within tolerance",
              AMOUNT_VENDOR: "same vendor and same amount",
              USER_CONFIRMED: "confirmed by you",
              DUPLICATE: "duplicate payment"}
SLOT_QUESTION = {
    "invoice_id": "Which invoice should I check? Please give the invoice number, e.g. **INV-1012**.",
    "vendor": "Which vendor should I reconcile? You can also say **all vendors**.",
    "payment_id": "Which payment is it? Please give the payment ID, e.g. **PAY-5004**.",
}
SLOT_LABEL = {"vendor": "vendor", "invoice_id": "invoice", "payment_id": "payment", "as_of": "as-of date"}


def inr(amount: float) -> str:
    """Format in Indian digit grouping: 1234567.5 -> ₹12,34,567.50"""
    neg = amount < 0
    whole, frac = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{'-' if neg else ''}₹{whole}.{frac}"


CURRENCY_SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£"}


def money(amount: float, currency: str = "INR") -> str:
    """₹ with Indian grouping for INR; symbol (or code) with 1,234.56 grouping otherwise."""
    if currency in ("INR", "", None):
        return inr(amount)
    sym = CURRENCY_SYMBOL.get(currency, currency + " ")
    return f"{'-' if amount < 0 else ''}{sym}{abs(amount):,.2f}"


def totals_by_currency(items, amount_of, currency_of=lambda x: x.currency) -> str:
    """'$1,000.00' or '$1,000.00 + €500.00' - never adds different currencies together."""
    sums: dict[str, float] = {}
    for it in items:
        sums[currency_of(it)] = sums.get(currency_of(it), 0.0) + amount_of(it)
    return " + ".join(money(v, c) for c, v in sorted(sums.items())) or inr(0)


def d(value: date) -> str:
    return value.strftime("%d %b %Y")


class ResponseGenerator:
    def __init__(self, repo):
        self.repo = repo

    def render(self, acts: list[Act]) -> str:
        parts = [getattr(self, f"_{a.type}", self._unknown)(a.data) for a in acts]
        return "\n\n".join(p for p in parts if p)

    def _cur(self, payment_id: str) -> str:
        return self.repo.payments[payment_id].currency

    def _vendor(self, vendor_id: str | None) -> str:
        return "all vendors" if vendor_id is None else self.repo.vendor_name(vendor_id)

    # ---- small talk / control -------------------------------------------------
    def _greet(self, _):
        return ("Hello! I help you reconcile vendor invoices with payments. Try *\"Reconcile Globex\"*, "
                "*\"Is INV-1003 paid?\"* or *\"What do we owe Acme as of 31 Oct 2026?\"*")

    def _goodbye(self, _):
        return "Goodbye! Your decisions in this session are saved."

    def _help(self, _):
        return ("I can:\n"
                "- **Check an invoice** - \"Is INV-1012 paid?\"\n"
                "- **Reconcile a vendor** - \"Reconcile Globex\" (I will ask you about ambiguous payments)\n"
                "- **Report balances** - \"Outstanding for Acme as of 31 Oct\", \"What is overdue?\"\n"
                "- **Show problem payments** - \"Show unmatched payments\"\n"
                "- **Record a match** - \"PAY-5004 is for INV-1007\"\n"
                "- **Export** - \"Export the report\" (CSV)\n\n"
                "You can correct me at any time, e.g. \"I meant Initrode\" or \"use 30 Nov instead\".")

    def _empty_input(self, _):
        return "I didn't get any text. What would you like to check?"

    def _cancelled(self, data):
        return "OK, I've dropped that question." if data.get("had_pending") else "OK. What would you like to do next?"

    def _out_of_scope(self, _):
        return ("Sorry, I can only help with invoices, payments and vendor balances. "
                "Type **help** to see what I can do.")

    def _unsupported_action(self, _):
        return ("I can't change records: I only read invoices and payments and match them. I won't mark an "
                "invoice as paid, move money, or delete or edit entries. If a payment is missing, record it in "
                "your accounting system and I'll pick it up on the next run.")

    def _not_understood(self, data):
        alts = [a for a, p in data.get("alternatives", []) if p > 0.1]
        hint = (" Did you mean " + " or ".join(f"*{a.replace('_', ' ')}*" for a in alts) + "?") if alts else ""
        return f"Sorry, I didn't understand that.{hint} Type **help** for examples."

    def _nothing_pending(self, _):
        return "There's nothing waiting for a yes/no or an option right now. What would you like to check?"

    def _nothing_to_correct(self, data):
        if data.get("same"):
            return "That's the value I'm already using, so nothing changed."
        return "There's nothing to correct yet. What would you like me to look up?"

    def _note(self, data):
        if data["code"] == "future_date":
            return (f"Note: {d(data['as_of'])} is after today ({d(data['today'])}). The figures include only "
                    "payments already in the data, so treat them as a projection.")
        return f"Note: there is no data before {d(data['earliest'])}."

    # ---- slot filling -----------------------------------------------------------
    def _ask_slot(self, data):
        q = SLOT_QUESTION[data["slot"]]
        hint = data.get("hint", {})
        if hint.get("vendors"):
            q += "\nVendors: " + ", ".join(hint["vendors"]) + "."
        if hint.get("invoices"):
            q += "\nThis vendor's invoices: " + ", ".join(hint["invoices"]) + "."
        return q

    def _slot_not_found(self, data):
        return f"I couldn't find a {SLOT_LABEL[data['slot']]} in \"{data['text']}\"."

    def _give_up_slot(self, data):
        return (f"I still couldn't find a {SLOT_LABEL[data['slot']]}, so I've stopped that request. "
                "Type **help** for examples.")

    def _clarify_vendor(self, data):
        opts = "\n".join(f"{i}. {name}" for i, (_, name) in enumerate(data["candidates"], 1))
        return f"Which vendor do you mean?\n{opts}"

    def _correction_applied(self, data):
        changes = "; ".join(
            f"{SLOT_LABEL[k]} {self._slot_text(k, old)} → **{self._slot_text(k, new)}**"
            for k, old, new in data["changes"])
        return f"Got it, I've changed the {changes}."

    def _slot_text(self, slot, value):
        if value is None:
            return "(none)"
        if slot == "vendor":
            return "all vendors" if value == "*" else self.repo.vendor_name(value)
        if slot == "as_of":
            return d(date.fromisoformat(value))
        return value

    # ---- errors -------------------------------------------------------------------
    def _error(self, data):
        code, value = data["code"], data.get("value")
        msgs = {
            "unknown_invoice": f"I couldn't find invoice **{value}**. Invoice numbers in this ledger run from "
                               f"INV-1001 to INV-{1000 + len(self.repo.invoices)}.",
            "unknown_payment": f"I couldn't find payment **{value}**. Payment IDs run from PAY-5001 to "
                               f"PAY-{5000 + len(self.repo.payments)}.",
            "invalid_date": f"**{value}** isn't a valid date. Please use a format like 31 Oct 2026, 2026-10-31 or "
                            "31/10/2026.",
            "vendor_mismatch": "Those belong to different vendors ({}), so I can't match them.".format(
                str(value).replace(":", " and ")),
            "invoice_already_settled": f"**{value}** is already fully paid by another payment, so I can't "
                                       "allocate this payment to it.",
            "payment_after_as_of": f"Payment **{value}** is dated after the as-of date I'm using.",
            "invalid_option": f"There's no option {value}. Please choose 1 to {data.get('count')}.",
            "not_an_option": f"{value} isn't one of the options. Please choose by number, or say **none** if "
                             "it's neither.",
        }
        return msgs.get(code, f"Something went wrong ({code}).")

    # ---- task results ---------------------------------------------------------------
    def _invoice_status(self, data):
        s = data["status"]
        lines = [f"**{s.invoice_id}** from {s.vendor_name} ({s.description}) - **{STATUS_LABEL[s.status]}** "
                 f"as of {d(data['as_of'])}.",
                 f"- Amount: {money(s.amount, s.currency)} · Paid: {money(s.paid, s.currency)} · Outstanding: **{money(s.outstanding, s.currency)}**",
                 f"- Invoice date {d(s.invoice_date)}, due {d(s.due_date)}"
                 + (f" ({s.days_overdue} days overdue)" if s.days_overdue else "")]
        if s.payments:
            rules = ", ".join(RULE_LABEL.get(r, r) for r in s.rules)
            lines.append(f"- Matched payments: {', '.join(s.payments)} ({rules})")
        if s.status == "pending_review":
            lines.append("- A payment may belong to this invoice but needs your decision. Say **show review "
                         "queue** to resolve it.")
        return "\n".join(lines)

    def _summary_table(self, summaries) -> str:
        rows = ["| Vendor | Invoices | Invoiced | Paid | Outstanding | Overdue | To review |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for s in summaries:
            c = s.currency
            rows.append(f"| {s.vendor_name} | {s.invoice_count} | {money(s.total_invoiced, c)} | {money(s.total_paid, c)} | "
                        f"{money(s.outstanding, c)} | {money(s.overdue, c)} | {s.pending_review} |")
        if len(summaries) > 1:
            t = lambda f: totals_by_currency(summaries, lambda s: getattr(s, f))  # noqa: E731
            rows.append(f"| **Total** | {sum(s.invoice_count for s in summaries)} | {t('total_invoiced')} | "
                        f"{t('total_paid')} | **{t('outstanding')}** | {t('overdue')} | "
                        f"{sum(s.pending_review for s in summaries)} |")
        return "\n".join(rows)

    def _reconcile_summary(self, data):
        issues = data["issues"]
        head = f"Reconciliation for **{self._vendor(data['vendor'])}** as of {d(data['as_of'])}:"
        lines = [head, self._summary_table(data["summaries"])]
        if data["vendor"] is not None and data["allocations"]:
            lines.append("Matched payments:\n" + "\n".join(
                f"- {a.payment_id} → {a.invoice_id}: {money(a.amount, self._cur(a.payment_id))} ({RULE_LABEL.get(a.rule, a.rule)})"
                for a in data["allocations"]))
        flags = []
        if issues["ambiguous"]:
            flags.append(f"{len(issues['ambiguous'])} payment(s) need your decision")
        if issues["unmatched"]:
            flags.append(f"{len(issues['unmatched'])} payment(s) match no invoice ({', '.join(issues['unmatched'])})")
        if issues["overpayments"]:
            flags.append("possible duplicate/over-payment: " +
                         ", ".join(f"{p} ({money(v, self._cur(p))})" for p, v in issues["overpayments"].items()))
        if issues["rejected"]:
            flags.append(f"{len(issues['rejected'])} payment(s) you marked for manual review")
        if flags:
            lines.append("Needs attention: " + "; ".join(flags) + ".")
        elif data["vendor"] is not None:
            lines.append("Everything matched - nothing needs your attention.")
        return "\n\n".join(lines)

    def _balance(self, data):
        rows = data["rows"]
        what = "Overdue invoices" if data["overdue_only"] else "Outstanding invoices"
        head = f"{what} for **{self._vendor(data['vendor'])}** as of {d(data['as_of'])}"
        if not rows:
            return head + (": none." if data["overdue_only"] else ": none - everything is paid.")
        total = sum(r.outstanding for r in rows)
        table = ["| Invoice | Vendor | Due | Outstanding | Status |", "| --- | --- | --- | ---: | --- |"]
        for r in rows:
            status = STATUS_LABEL[r.status] + (f", {r.days_overdue} days late" if r.days_overdue else "")
            table.append(f"| {r.invoice_id} | {r.vendor_name} | {d(r.due_date)} | {money(r.outstanding, r.currency)} | {status} |")
        tail = f"**Total: {totals_by_currency(rows, lambda r: r.outstanding)}** across {len(rows)} invoice(s)."
        pending = sum(1 for r in rows if r.status == "pending_review")
        if pending:
            tail += f" {pending} of them may already be paid - say **show review queue** to confirm."
        return f"{head}:\n\n" + "\n".join(table) + "\n\n" + tail

    def _unmatched(self, data):
        issues, pays = data["issues"], data["payments"]
        head = f"Payments needing attention for **{self._vendor(data['vendor'])}** as of {d(data['as_of'])}:"
        lines = []
        for pid in issues["unmatched"]:
            p = pays[pid]
            lines.append(f"- **{pid}** {money(p.amount, p.currency)} on {d(p.payment_date)} (\"{p.reference}\") - no matching invoice")
        for pid, amt in issues["overpayments"].items():
            p = pays[pid]
            lines.append(f"- **{pid}** {money(p.amount, p.currency)} (\"{p.reference}\") - {money(amt, p.currency)} not allocated; "
                         "possible duplicate payment")
        for a in issues["ambiguous"]:
            p = pays[a.payment_id]
            lines.append(f"- **{a.payment_id}** {money(p.amount, p.currency)} - could match "
                         + " or ".join("+".join(g) for g in a.options) + " (needs your decision)")
        for pid in issues["rejected"]:
            p = pays[pid]
            lines.append(f"- **{pid}** {money(p.amount, p.currency)} - you marked it for manual review")
        if not lines:
            return head + " none."
        return head + "\n" + "\n".join(lines)

    def _review_queue(self, data):
        n = len(data["items"])
        prefix = ""
        if data.get("widened_from"):
            prefix = f"Nothing needs your review for {self._vendor(data['widened_from'])}, but across all vendors "
        if not n:
            return f"Nothing needs your review for {self._vendor(data['vendor'])}."
        if prefix:
            return f"{prefix}{n} payment(s) need your decision. Let's go through them."
        return f"{n} payment(s) need your decision. Let's go through them."

    def _ask_choose(self, data):
        p = data["payment"]
        opts = "\n".join(
            f"{i}. " + " + ".join(f"**{inv.invoice_id}** ({inv.description}, {d(inv.invoice_date)}, {money(inv.amount, inv.currency)})"
                                  for inv in group)
            for i, group in enumerate(data["options"], 1))
        more = f"\n\n({data['remaining']} more after this.)" if data["remaining"] else ""
        return (f"Payment **{p.payment_id}** of {money(p.amount, p.currency)} on {d(p.payment_date)} (reference \"{p.reference}\") "
                f"could pay more than one invoice:\n{opts}\n\nWhich one is it? Reply with the option number or "
                f"invoice number, or **none**.{more}")

    def _ask_confirm_combined(self, data):
        p = data["payment"]
        invs = " + ".join(f"**{i.invoice_id}** ({money(i.amount, i.currency)})" for i in data["invoices"])
        more = f"\n\n({data['remaining']} more after this.)" if data["remaining"] else ""
        return (f"Payment **{p.payment_id}** of {money(p.amount, p.currency)} (reference \"{p.reference}\") equals {invs} together. "
                f"Does it pay both invoices? (yes/no){more}")

    def _reask_choose(self, data):
        return f"Please pick an option between 1 and {data['count']} for {data['payment_id']}, or say **none**."

    def _reask_confirm(self, data):
        return f"Please answer **yes** or **no**: does {data['payment_id']} pay both invoices?"

    def _resolution_applied(self, data):
        p, s = data["payment"], data["summary"]
        if not data["invoice_ids"]:
            return (f"OK, I've left **{p.payment_id}** unmatched and flagged it for manual review. "
                    f"{s.vendor_name} still has {money(s.outstanding, s.currency)} outstanding.")
        verb = {"manual": "Recorded", "confirmed": "Confirmed", "chosen": "Done"}[data["how"]]
        prefix = ""
        if data.get("replaced") is not None:
            prev = ", ".join(data["replaced"]) or "unmatched"
            prefix = f"Updated your earlier decision (it was {prev}). "
        st = "; ".join(f"{x.invoice_id} is now **{STATUS_LABEL[x.status].lower()}**" for x in data["statuses"])
        return (f"{prefix}{verb}: **{p.payment_id}** ({money(p.amount, p.currency)}) → {', '.join(data['invoice_ids'])}. {st}. "
                f"{s.vendor_name} outstanding is now **{money(s.outstanding, s.currency)}** ({money(s.overdue, s.currency)} overdue).")

    def _export(self, data):
        return (f"Exported {data['rows']} invoice rows for {self._vendor(data['vendor'])} as of {d(data['as_of'])} "
                f"to `{Path(data['path']).name}` (in the `output/` folder). Use the **Download** button in the sidebar.")

    def _unknown(self, data):
        return ""
