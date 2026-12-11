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
    "lookup_id": "Which invoice or payment should I look up? For example **INV-1012** or **PAY-5004**.",
}
SLOT_LABEL = {"vendor": "vendor", "invoice_id": "invoice", "payment_id": "payment", "as_of": "as-of date",
              "lookup_id": "invoice or payment number"}
PAYMENT_STATUS_LABEL = {"matched": "Matched", "unmatched": "No matching invoice", "duplicate": "Possible duplicate",
                        "pending_review": "Needs your decision", "after_as_of": "Dated after the as-of date"}
LIST_LIMIT = 15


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

    def _date_info(self, data):
        extra = "" if data["as_of"] == data["today"] else f" Your questions currently use **{d(data['as_of'])}** as the as-of date."
        return (f"I treat **{d(data['today'])}** as today.{extra} Add \"as of <date>\" to any question to see the "
                "position on another date.")

    def _help(self, _):
        return ("I can:\n"
                "- **Check an invoice** - \"Is INV-1012 paid?\"\n"
                "- **Reconcile a vendor** - \"Reconcile Globex\" (I will ask you about ambiguous payments)\n"
                "- **Report balances** - \"Outstanding for Acme as of 31 Oct\", \"What is overdue?\"\n"
                "- **Show problem payments** - \"Show unmatched payments\"\n"
                "- **Record a match** - \"PAY-5004 is for INV-1007\"\n"
                "- **Answer questions about the data** - \"How many invoices are processed?\", \"Find the payment tied "
                "to INV-1012\", \"What is PAY-5010 for?\", \"Total paid to Globex in October\", \"Average invoice "
                "amount\", \"Top 5 payments\", \"Invoices above 20k due in December\", \"Which vendor do we owe "
                "the most?\", \"Any invoices with no payment?\"\n"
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
        return (f"Sorry, I didn't understand that.{hint} You can ask about invoices, payments and vendors in your own "
                "words - for example \"How many invoices are overdue?\", \"Find the payment tied to INV-1012\" or "
                "\"Total paid to Acme in October\". Type **help** for more.")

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

    # ---- open questions ----------------------------------------------------------------
    STATUS_ADJ = {"paid": "paid", "unpaid": "unpaid", "overdue": "overdue", "partially_paid": "part-paid",
                  "paid_late": "late-paid",
                  "matched": "matched", "unmatched": "unmatched", "duplicate": "duplicate"}

    def _noun(self, spec, count: int | None = None) -> str:
        """'9 overdue invoices', '1 unmatched payment', 'unpaid invoice'."""
        noun = spec.target if count != 1 else spec.target[:-1]
        adj = " ".join(self.STATUS_ADJ[x] for x in spec.statuses if x in self.STATUS_ADJ)
        if spec.currency:
            adj = (adj + " " + spec.currency).strip()
        words = [str(count)] if count is not None else []
        suffix = " awaiting your review" if "pending_review" in spec.statuses else ""
        if "no_payment" in spec.statuses:
            suffix += " with no payment at all"
        return " ".join(words + ([adj] if adj else []) + [noun]) + suffix

    def _describe_filters(self, spec, as_of) -> str:
        parts = []
        if spec.vendor not in (None, "*"):
            parts.append(f"for {self.repo.vendor_name(spec.vendor)}")
        if spec.min_amount is not None and spec.max_amount is not None:
            parts.append(f"between {spec.min_amount:,.0f} and {spec.max_amount:,.0f}")
        elif spec.min_amount is not None:
            parts.append(f"above {spec.min_amount:,.0f}")
        elif spec.max_amount is not None:
            parts.append(f"below {spec.max_amount:,.0f}")
        if spec.date_field:
            label = {"invoice_date": "issued", "due_date": "due", "payment_date": "made"}[spec.date_field]
            if spec.date_from and spec.date_to:
                parts.append(f"{label} {d(date.fromisoformat(spec.date_from))} – {d(date.fromisoformat(spec.date_to))}")
            elif spec.date_from:
                parts.append(f"{label} on or after {d(date.fromisoformat(spec.date_from))}")
            else:
                parts.append(f"{label} on or before {d(date.fromisoformat(spec.date_to))}")
        return (" " + ", ".join(parts) if parts else "") + f" (as of {d(as_of)})"

    def _breakdown(self, res) -> str:
        if not res.breakdown:
            return ""
        labels = STATUS_LABEL if res.spec.target == "invoices" else {
            "matched": "matched to invoices", "unmatched": "with no matching invoice",
            "duplicate": "possible duplicates", "pending_review": "awaiting your decision"}
        return "; ".join(f"{n} {labels.get(k, k).lower()}" for k, n in
                         sorted(res.breakdown.items(), key=lambda kv: -kv[1]))

    def _invoice_table(self, rows) -> str:
        out = ["| Invoice | Vendor | Issued | Due | Amount | Outstanding | Status |",
               "| --- | --- | --- | --- | ---: | ---: | --- |"]
        for r in rows[:LIST_LIMIT]:
            out.append(f"| {r.invoice_id} | {r.vendor_name} | {d(r.invoice_date)} | {d(r.due_date)} | "
                       f"{money(r.amount, r.currency)} | {money(r.outstanding, r.currency)} | {STATUS_LABEL[r.status]} |")
        return "\n".join(out)

    def _payment_table(self, rows) -> str:
        out = ["| Payment | Vendor | Date | Amount | Reference | Status | Invoices |",
               "| --- | --- | --- | ---: | --- | --- | --- |"]
        for r in rows[:LIST_LIMIT]:
            p = r.payment
            out.append(f"| {p.payment_id} | {r.vendor_name} | {d(p.payment_date)} | {money(p.amount, p.currency)} | "
                       f"{p.reference} | {PAYMENT_STATUS_LABEL[r.status]} | {', '.join(r.invoices) or '-'} |")
        return "\n".join(out)

    def _query_result(self, data):
        res = data["result"]
        spec, noun = res.spec, res.spec.target
        filters = self._describe_filters(spec, res.as_of)
        if noun == "vendors":
            if spec.op == "count":
                return f"There are **{res.count} vendors** in the ledger{filters}."
            if spec.op in ("max", "min") and res.rows:
                most = "the most" if spec.op == "max" else "the least"
                label = {"outstanding": f"we owe {most}", "overdue": f"with {most} overdue",
                         "total_paid": f"we have paid {most}", "total_invoiced": f"that invoiced {most}"
                         }[spec.measure or "total_invoiced"]
                parts = [f"**{v.vendor_name}** ({money(getattr(v, spec.measure or 'total_invoiced'), v.currency)})"
                         for v in res.rows]
                per = " per currency" if len(parts) > 1 else ""
                return f"Vendor {label}{per}{filters}: " + "; ".join(parts) + "."
            return f"**{res.count} vendors**{filters}:\n\n" + self._summary_table(res.rows)
        later = ""
        if res.not_yet_recorded and not spec.date_field:
            n = res.not_yet_recorded
            later = (f" {n} more {noun if n != 1 else noun[:-1]} {'are' if n != 1 else 'is'} dated after "
                     f"{d(res.as_of)} and not included.")
        if res.count == 0:
            return f"No {self._noun(spec)} found{filters}."
        what = "outstanding amount" if res.measure == "outstanding" else "amount"
        if spec.op == "count":
            return f"**{self._noun(spec, res.count)}**{filters}: {self._breakdown(res)}.{later}"
        if spec.op in ("sum", "avg"):
            label = "Total" if spec.op == "sum" else "Average"
            if len(res.values) == 1:
                ccy, amount = next(iter(res.values.items()))
                value = money(amount, ccy)
            else:   # never combine currencies: one figure per currency
                value = "; ".join(f"{money(v, c)} ({c})" for c, v in sorted(res.values.items()))
            return f"{label} {what} of {self._noun(spec, res.count)}{filters}: **{value}**.{later}"
        if spec.op == "first":
            word = "Most recent" if spec.sort == "date_desc" else "Oldest"
            r = res.rows[0]
            if noun == "payments":
                p = r.payment
                return (f"{word} {self._noun(spec, 1)[2:]}{filters}: **{p.payment_id}**, {money(p.amount, p.currency)} "
                        f"to {r.vendor_name} on {d(p.payment_date)} ({PAYMENT_STATUS_LABEL[r.status].lower()}).")
            return (f"{word} {self._noun(spec, 1)[2:]}{filters}: **{r.invoice_id}** from {r.vendor_name}, issued "
                    f"{d(r.invoice_date)}, due {d(r.due_date)}, {money(r.amount, r.currency)} "
                    f"({STATUS_LABEL[r.status].lower()}"
                    + (f", {money(r.outstanding, r.currency)} outstanding, {r.days_overdue} days overdue"
                       if r.days_overdue else "") + ").")
        if spec.op in ("max", "min"):
            word = "Largest" if spec.op == "max" else "Smallest"
            r = res.rows[0]
            if noun == "payments":
                p = r.payment
                return (f"{word} {self._noun(spec, 1)[2:]}{filters}: **{p.payment_id}**, {money(p.amount, p.currency)} "
                        f"to {r.vendor_name} on {d(p.payment_date)} ({PAYMENT_STATUS_LABEL[r.status].lower()}"
                        f"{' → ' + ', '.join(r.invoices) if r.invoices else ''}).")
            amt = r.outstanding if res.measure == "outstanding" else r.amount
            return (f"{word} {self._noun(spec, 1)[2:]} by {what}{filters}: **{r.invoice_id}** from {r.vendor_name}, "
                    f"{money(amt, r.currency)} ({STATUS_LABEL[r.status].lower()}, due {d(r.due_date)}).")
        table = self._invoice_table(res.rows) if noun == "invoices" else self._payment_table(res.rows)
        shown = min(len(res.rows), LIST_LIMIT)
        total = len(res.rows)
        head = f"**{self._noun(spec, res.count)}**{filters}"
        if spec.limit:
            head = f"Top {total} of {self._noun(spec, res.count)}{filters}"
        tail = ""
        if total > shown:
            tail = f"\n\nShowing the first {shown} of {total}. Say **export the report** for the full list as CSV."
        return f"{head}:\n\n{table}{tail}"

    def _payment_detail(self, data):
        r, as_of = data["row"], data["as_of"]
        p = r.payment
        lines = [f"**{p.payment_id}** – {money(p.amount, p.currency)} to {r.vendor_name} on {d(p.payment_date)} "
                 f"({p.method or 'payment'}, reference \"{p.reference}\").",
                 f"- Status as of {d(as_of)}: **{PAYMENT_STATUS_LABEL[r.status]}**"]
        if r.status == "matched":
            lines.append(f"- Applied to: {', '.join(r.invoices)} ({RULE_LABEL.get(r.rule, r.rule)}); "
                         f"{money(r.allocated, p.currency)} allocated")
            extra = round(p.amount - r.allocated, 2)
            if extra > 0.005:
                lines.append(f"- {money(extra, p.currency)} of it was not needed by the invoice(s)")
        elif r.status == "pending_review":
            lines.append(f"- Could belong to {', '.join(r.invoices)}. Say **what needs my review** to decide.")
        elif r.status == "duplicate":
            lines.append("- The invoice it quotes is already paid, so this looks like a duplicate payment.")
        elif r.status == "unmatched":
            lines.append("- No open invoice of this vendor matches its reference or amount.")
        return "\n".join(lines)

    def _invoice_payments(self, data):
        s, as_of = data["status"], data["as_of"]
        head = (f"**{s.invoice_id}** ({s.vendor_name}, {money(s.amount, s.currency)}, "
                f"{STATUS_LABEL[s.status].lower()} as of {d(as_of)})")
        if data["allocated"]:
            lines = [f"{head} is tied to:"]
            for p, amt, rule in data["allocated"]:
                lines.append(f"- **{p.payment_id}** on {d(p.payment_date)}: {money(amt, p.currency)} applied "
                             f"(payment {money(p.amount, p.currency)}, reference \"{p.reference}\"; "
                             f"{RULE_LABEL.get(rule, rule)})")
            if s.outstanding > 0:
                lines.append(f"- Still outstanding: **{money(s.outstanding, s.currency)}**")
            return "\n".join(lines)
        if data["candidates"]:
            ids = ", ".join(p.payment_id for p in data["candidates"])
            return f"{head} has no confirmed payment yet, but {ids} may belong to it. Say **what needs my review** to decide."
        if data["later"]:
            ids = ", ".join(f"{p.payment_id} ({d(p.payment_date)})" for p in data["later"])
            return f"{head} has no payment up to {d(as_of)}. A later payment quotes it: {ids}."
        return f"{head} has no payment tied to it yet."

    def _export(self, data):
        return (f"Exported {data['rows']} {(data.get('what') or 'invoices')[:-1]} rows for {self._vendor(data['vendor'])} as of {d(data['as_of'])} "
                f"to `{Path(data['path']).name}` (in the `output/` folder). Use the **Download** button in the sidebar.")

    def _unknown(self, data):
        return ""
