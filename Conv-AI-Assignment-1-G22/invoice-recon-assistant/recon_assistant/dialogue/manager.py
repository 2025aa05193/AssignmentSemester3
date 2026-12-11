"""Dialogue manager: decides what the assistant does next.

Owner: Member 2 (dialogue manager).

Input : an NLUResult (intent + entities) and the session's DialogueState.
Output: a list of dialogue acts - small typed records (`Act`) that say WHAT to
        communicate. The response generator (Member 4) decides HOW to say it.

Policy, in order:
1. A pending question (missing slot, ambiguous match, combined-payment
   confirmation, unclear vendor) gets first claim on the user's message.
2. Corrections re-run the last task with the corrected slot values.
3. Follow-ups ("and for Globex?") re-run the last task with the new slot.
4. Task intents merge new entities into the context, check required slots, ask
   for anything missing, validate values and call the reconciliation service.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ..nlu.entities import ALL_VENDORS
from ..nlu.pipeline import NLUResult
from ..nlu.query_parser import QuerySpec, parse_query
from ..reconciliation.matcher import COMBINED
from ..reconciliation.query import QueryEngine
from ..reconciliation.service import ReconciliationService, ValidationError
from .state import DialogueState, Pending

log = logging.getLogger(__name__)

TASK_INTENTS = {"invoice_status", "reconcile", "outstanding_balance", "overdue_invoices", "data_query",
                "payment_lookup",
                "unmatched_payments", "review_queue", "manual_match", "export_report"}
REQUIRED_SLOTS = {"invoice_status": ["invoice_id"], "reconcile": ["vendor"],
                  "manual_match": ["payment_id", "invoice_id"]}
MAX_ATTEMPTS = 2


@dataclass
class Act:
    type: str
    data: dict = field(default_factory=dict)


class DialogueManager:
    def __init__(self, service: ReconciliationService, today: date, output_dir: Path, threshold: float = 0.45):
        self.svc = service
        self.repo = service.repo
        self.today = today
        self.output_dir = Path(output_dir)
        self.threshold = threshold
        self.query = QueryEngine(service)
        # Earliest date in the loaded ledger (not hard-coded: another ledger may be loaded).
        dates = [i.invoice_date for i in self.repo.invoices.values()]
        self.earliest = min(dates) if dates else today

    # =====================================================================
    def handle(self, nlu: NLUResult, state: DialogueState) -> list[Act]:
        state.turn += 1
        intent = nlu.intent
        if intent == "empty":
            return [Act("empty_input")]
        if intent == "cancel":
            had = state.pending is not None
            state.pending = None
            return [Act("cancelled", {"had_pending": had})]
        if state.pending:
            acts = self._handle_pending(nlu, state)
            if acts is not None:
                return acts
        if intent == "correction":
            return self._handle_correction(nlu, state)
        if intent == "followup":
            return self._handle_followup(nlu, state)
        if intent in ("affirm", "deny", "choose_option"):
            return [Act("nothing_pending")]
        if nlu.source == "ml_low_confidence":
            guessed = self._guess_from_entities(nlu, state)
            if guessed:
                intent = guessed
            else:
                return [Act("not_understood", {"alternatives": nlu.alternatives})]
        if intent in ("greet", "goodbye", "help", "out_of_scope", "unsupported_action"):
            return [Act(intent)]
        if intent == "date_info":
            return [Act("date_info", {"today": self.today, "as_of": state.as_of(self.today)})]
        if intent in TASK_INTENTS:
            return self._run_task(intent, nlu, state)
        return [Act("not_understood", {"alternatives": nlu.alternatives})]

    # =====================================================================
    # slot handling
    def _merge_entities(self, nlu: NLUResult, state: DialogueState, reason: str,
                        dates_as_of: bool = True) -> list[Act]:
        """Copy entities into slots. Returns error acts for invalid values."""
        ents, errors = nlu.entities, []
        if ents.invalid_dates:
            errors.append(Act("error", {"code": "invalid_date", "value": ents.invalid_dates[0]}))
        if ents.vendor_candidates:
            errors.append(Act("clarify_vendor", {"candidates": ents.vendor_candidates}))
        vendor = ents.first("vendors")
        if vendor and state.set_slot("vendor", vendor, reason):
            # Drop ids that belong to another vendor so stale context is not reused.
            for slot, table in (("invoice_id", self.repo.invoices), ("payment_id", self.repo.payments)):
                cur = state.slots.get(slot)
                if cur and vendor != ALL_VENDORS and cur in table and table[cur].vendor_id != vendor:
                    state.set_slot(slot, None, "vendor changed")
        if ents.first("invoice_ids"):
            state.set_slot("invoice_id", ents.first("invoice_ids"), reason)
        if ents.first("payment_ids"):
            state.set_slot("payment_id", ents.first("payment_ids"), reason)
        d = ents.first("dates")
        if d and dates_as_of:
            state.set_slot("as_of", d, reason)
        return errors

    def _missing(self, intent: str, state: DialogueState) -> str | None:
        for slot in REQUIRED_SLOTS.get(intent, []):
            if not state.slots.get(slot):
                return slot
        return None

    def _ask(self, intent: str, slot: str, state: DialogueState, attempts: int = 0) -> Act:
        state.pending = Pending(kind="slot", intent=intent, slot=slot, attempts=attempts)
        hint = {}
        if slot == "vendor":
            hint["vendors"] = [v.name for v in self.repo.vendors.values()]
        if slot == "invoice_id" and state.slots.get("vendor") not in (None, ALL_VENDORS):
            hint["invoices"] = [i.invoice_id for i in self.repo.invoices_for(state.slots["vendor"])]
        return Act("ask_slot", {"slot": slot, "intent": intent, "hint": hint, "attempt": attempts})

    # =====================================================================
    def _run_task(self, intent: str, nlu: NLUResult | None, state: DialogueState,
                  merge: bool = True) -> list[Act]:
        acts: list[Act] = []
        if merge and nlu is not None:
            # In open questions a date is usually a filter ("paid after 15 Oct"), not the as-of date,
            # unless the user says "as of".
            dates_as_of = intent != "data_query" or bool(re.search(r"\bas (of|at|on)\b", nlu.cleaned, re.I))
            errors = self._merge_entities(nlu, state, f"turn {state.turn}: {intent}", dates_as_of)
            if errors:
                if errors[0].type == "clarify_vendor":
                    state.pending = Pending(kind="vendor", intent=intent, options=[[c] for c in errors[0].data["candidates"]])
                    return [Act("clarify_vendor", {"candidates": [(c, self.repo.vendor_name(c)) for c in errors[0].data["candidates"]]})]
                return errors
        if intent == "manual_match" and nlu is not None and len(nlu.entities.invoice_ids) > 1:
            invoice_group = [v.value for v in nlu.entities.invoice_ids if not v.negated]
        else:
            invoice_group = [state.slots["invoice_id"]] if state.slots.get("invoice_id") else []

        missing = self._missing(intent, state)
        if missing:
            return acts + [self._ask(intent, missing, state)]
        state.pending = None
        as_of = state.as_of(self.today)
        acts += self._date_notes(as_of)
        prev_query = (state.last_task or {}).get("query")
        state.last_task = {"intent": intent, "slots": dict(state.slots), "query": prev_query}
        try:
            handler = getattr(self, f"_task_{intent}")
            if intent == "manual_match":
                acts += handler(state, as_of, invoice_group)
            elif intent in ("data_query", "payment_lookup"):
                acts += handler(state, as_of, nlu)
            else:
                acts += handler(state, as_of)
        except ValidationError as exc:
            acts.append(self._validation_act(exc, state, intent))
        return acts

    def _date_notes(self, as_of: date) -> list[Act]:
        if as_of > self.today:
            return [Act("note", {"code": "future_date", "as_of": as_of, "today": self.today})]
        if as_of < self.earliest:
            return [Act("note", {"code": "before_data", "as_of": as_of, "earliest": self.earliest})]
        return []

    def _validation_act(self, exc: ValidationError, state: DialogueState, intent: str) -> Act:
        code, _, detail = str(exc).partition(":")
        # Do not keep an invalid id in context.
        if code == "unknown_invoice":
            state.set_slot("invoice_id", None, "invalid id")
        if code == "unknown_payment":
            state.set_slot("payment_id", None, "invalid id")
        return Act("error", {"code": code, "value": detail, "intent": intent})

    def _vendor_filter(self, state: DialogueState) -> str | None:
        v = state.slots.get("vendor")
        return None if v in (None, ALL_VENDORS) else v

    # ---- task handlers ---------------------------------------------------------
    def _task_invoice_status(self, state, as_of):
        status = self.svc.invoice_status(state.slots["invoice_id"], as_of, state.overrides_tuple())
        state.set_slot("vendor", status.vendor_id, "inferred from invoice")
        state.last_report = {"intent": "invoice_status", "vendor": status.vendor_id, "as_of": as_of.isoformat()}
        return [Act("invoice_status", {"status": status, "as_of": as_of})]

    def _task_reconcile(self, state, as_of):
        vendor = self._vendor_filter(state)
        ov = state.overrides_tuple()
        summaries = self.svc.vendor_summaries(as_of, vendor, ov)
        issues = self.svc.payment_issues(as_of, vendor, ov)
        result = self.svc.run(as_of, ov)
        allocs = [a for a in result.allocations
                  if vendor is None or self.repo.payments[a.payment_id].vendor_id == vendor]
        state.last_report = {"intent": "reconcile", "vendor": vendor, "as_of": as_of.isoformat()}
        acts = [Act("reconcile_summary", {"vendor": vendor, "summaries": summaries, "issues": issues,
                                          "allocations": allocs, "as_of": as_of})]
        acts += self._ask_next_ambiguity(state, as_of, vendor)
        return acts

    def _task_outstanding_balance(self, state, as_of, overdue_only=False):
        vendor = self._vendor_filter(state)
        ov = state.overrides_tuple()
        rows = self.svc.outstanding(as_of, vendor, ov, overdue_only)
        summaries = self.svc.vendor_summaries(as_of, vendor, ov)
        state.last_report = {"intent": "overdue_invoices" if overdue_only else "outstanding_balance",
                             "vendor": vendor, "as_of": as_of.isoformat()}
        return [Act("balance", {"vendor": vendor, "rows": rows, "summaries": summaries, "as_of": as_of,
                                "overdue_only": overdue_only})]

    def _task_overdue_invoices(self, state, as_of):
        return self._task_outstanding_balance(state, as_of, overdue_only=True)

    def _task_unmatched_payments(self, state, as_of):
        vendor = self._vendor_filter(state)
        issues = self.svc.payment_issues(as_of, vendor, state.overrides_tuple())
        payments = {pid: self.repo.payments[pid] for pid in
                    [*issues["unmatched"], *issues["rejected"], *issues["overpayments"],
                     *[a.payment_id for a in issues["ambiguous"]]]}
        return [Act("unmatched", {"vendor": vendor, "issues": issues, "payments": payments, "as_of": as_of})]

    def _task_review_queue(self, state, as_of):
        vendor = self._vendor_filter(state)
        amb = self.svc.payment_issues(as_of, vendor, state.overrides_tuple())["ambiguous"]
        widened_from = None
        if not amb and vendor is not None:
            # Nothing for the vendor in context: widen to all vendors rather than reply "nothing".
            widened_from, vendor = vendor, None
            amb = self.svc.payment_issues(as_of, None, state.overrides_tuple())["ambiguous"]
            if amb:
                state.set_slot("vendor", amb[0].vendor_id, "review queue")
        acts = [Act("review_queue", {"vendor": vendor, "items": amb, "as_of": as_of, "widened_from": widened_from})]
        return acts + self._ask_next_ambiguity(state, as_of, None if widened_from else vendor)

    def _task_manual_match(self, state, as_of, invoice_group):
        pid = state.slots["payment_id"]
        group = tuple(invoice_group)
        ov = state.overrides_tuple()
        self.svc.validate_manual_match(pid, group, as_of, ov)
        before = state.overrides.get(pid)
        acts = [self._apply_resolution(state, pid, list(group), as_of, "manual")]
        if before is not None and before != list(group):
            acts[0].data["replaced"] = before
        state.set_slot("invoice_id", None, "match recorded")
        return acts

    def _task_data_query(self, state, as_of, nlu):
        """Open questions: counts, totals, averages, extremes, filtered and ranked lists."""
        if nlu is not None and nlu.intent == "data_query":
            vendor = nlu.entities.first("vendors")            # scope only to a vendor named in this question
            spec = parse_query(nlu.cleaned, self.today, vendor)
        else:                                                  # follow-up / correction: reuse the last question
            prev = state.last_task.get("query")
            spec = QuerySpec.from_dict(prev) if prev else QuerySpec(op="count")
            spec.vendor = state.slots.get("vendor")
            if nlu is not None:                                # "and in October?" changes the period
                extra = parse_query(nlu.cleaned, self.today)
                if extra.date_field:
                    spec.date_field = spec.date_field or extra.date_field
                    spec.date_from, spec.date_to = extra.date_from, extra.date_to
        state.last_task["query"] = spec.to_dict()
        result = self.query.run(spec, as_of, state.overrides_tuple())
        if spec.op == "list" and spec.target != "vendors":
            state.last_report = {"intent": "data_query", "vendor": None if spec.vendor in (None, "*") else spec.vendor,
                                 "as_of": as_of.isoformat(), "query": spec.to_dict()}
        return [Act("query_result", {"result": result})]

    def _task_payment_lookup(self, state, as_of, nlu):
        """'Find the payment tied to INV-1054' / 'What is PAY-5010 for?'"""
        ents = nlu.entities if nlu is not None else None
        pay_id = ents.first("payment_ids") if ents else None
        inv_id = ents.first("invoice_ids") if ents else None
        if not pay_id and not inv_id:                       # follow-up or slot answer: use context
            inv_id, pay_id = state.slots.get("invoice_id"), state.slots.get("payment_id")
        ov = state.overrides_tuple()
        if pay_id and not inv_id:
            row = self.query.lookup_payment(pay_id, as_of, ov)
            if row is None:
                raise ValidationError(f"unknown_payment:{pay_id}")
            state.set_slot("vendor", row.payment.vendor_id, "inferred from payment")
            return [Act("payment_detail", {"row": row, "as_of": as_of})]
        if inv_id:
            if inv_id not in self.repo.invoices:
                raise ValidationError(f"unknown_invoice:{inv_id}")
            info = self.query.payments_for_invoice(inv_id, as_of, ov)
            state.set_slot("vendor", info["status"].vendor_id, "inferred from invoice")
            return [Act("invoice_payments", {**info, "as_of": as_of})]
        state.pending = Pending(kind="slot", intent="payment_lookup", slot="invoice_id")
        return [Act("ask_slot", {"slot": "lookup_id", "intent": "payment_lookup", "hint": {}, "attempt": 0})]

    def _task_export_report(self, state, as_of):
        rep = state.last_report or {"intent": "outstanding_balance", "vendor": None, "as_of": as_of.isoformat()}
        rep_as_of = date.fromisoformat(rep["as_of"])
        if rep["intent"] == "data_query" and rep.get("query"):
            spec = QuerySpec.from_dict(rep["query"])
            name = f"query_{state.session_id[:8]}_{spec.target}_{rep_as_of.isoformat()}.csv"
            path, rows = self.query.export(spec, rep_as_of, self.output_dir / name, state.overrides_tuple())
            return [Act("export", {"path": str(path), "rows": rows, "vendor": rep.get("vendor"), "as_of": rep_as_of,
                                   "what": spec.target})]
        name = f"reconciliation_{state.session_id[:8]}_{rep.get('vendor') or 'ALL'}_{rep_as_of.isoformat()}.csv"
        path = self.svc.export_csv(self.output_dir / name, rep_as_of, rep.get("vendor"), state.overrides_tuple())
        rows = len(self.svc.statuses(rep_as_of, rep.get("vendor"), state.overrides_tuple()))
        return [Act("export", {"path": str(path), "rows": rows, "vendor": rep.get("vendor"), "as_of": rep_as_of})]

    # =====================================================================
    # ambiguity resolution
    def _ask_next_ambiguity(self, state: DialogueState, as_of: date, vendor: str | None) -> list[Act]:
        amb = self.svc.payment_issues(as_of, vendor, state.overrides_tuple())["ambiguous"]
        if not amb:
            return []
        a = amb[0]
        pay = self.repo.payments[a.payment_id]
        options = [[inv for inv in group] for group in a.options]
        details = [[self.repo.invoices[i] for i in group] for group in options]
        if a.kind == COMBINED:
            state.pending = Pending(kind="confirm", payment_id=a.payment_id, options=options)
            return [Act("ask_confirm_combined", {"payment": pay, "invoices": details[0], "remaining": len(amb) - 1})]
        state.pending = Pending(kind="choose", payment_id=a.payment_id, options=options)
        return [Act("ask_choose", {"payment": pay, "options": details, "remaining": len(amb) - 1})]

    def _apply_resolution(self, state: DialogueState, payment_id: str, invoice_ids: list[str],
                          as_of: date, how: str) -> Act:
        state.overrides[payment_id] = invoice_ids
        state.decisions.append({"turn": state.turn, "payment_id": payment_id, "invoice_ids": invoice_ids,
                                "decision": "rejected" if not invoice_ids else how})
        ov = state.overrides_tuple()
        statuses = [self.svc.invoice_status(i, as_of, ov) for i in invoice_ids]
        pay = self.repo.payments[payment_id]
        summary = self.svc.vendor_summaries(as_of, pay.vendor_id, ov)[0]
        return Act("resolution_applied", {"payment": pay, "invoice_ids": invoice_ids, "statuses": statuses,
                                          "summary": summary, "how": how, "as_of": as_of})

    def _handle_pending(self, nlu: NLUResult, state: DialogueState) -> list[Act] | None:
        """Returns acts if the message answered (or failed to answer) the pending
        question; None if the user moved on to something else."""
        p = state.pending
        ents = nlu.entities
        new_task = nlu.intent in TASK_INTENTS and nlu.confidence >= self.threshold and nlu.source != "ml_low_confidence"
        as_of = state.as_of(self.today)

        if p.kind == "slot":
            value = None
            if p.slot == "vendor":
                value = ents.first("vendors")
                if ents.vendor_candidates:
                    state.pending = Pending(kind="vendor", intent=p.intent, options=[[c] for c in ents.vendor_candidates])
                    return [Act("clarify_vendor", {"candidates": [(c, self.repo.vendor_name(c)) for c in ents.vendor_candidates]})]
            elif p.slot == "invoice_id":
                value = ents.first("invoice_ids") or (ents.first("payment_ids") if p.intent == "payment_lookup"
                                                      else None)
            elif p.slot == "payment_id":
                value = ents.first("payment_ids")
            if value:
                intent = p.intent
                state.pending = None
                # Also merge any other entities the user supplied in the answer.
                return self._run_task(intent, nlu, state)
            if new_task or nlu.intent in ("greet", "help", "goodbye", "unsupported_action"):
                state.pending = None
                return None
            if nlu.intent == "correction" or nlu.intent == "followup":
                state.pending = None
                return None
            if p.attempts + 1 >= MAX_ATTEMPTS:
                state.pending = None
                return [Act("give_up_slot", {"slot": p.slot, "intent": p.intent})]
            act = self._ask(p.intent, p.slot, state, p.attempts + 1)
            extra = [Act("error", {"code": "invalid_date", "value": ents.invalid_dates[0]})] if ents.invalid_dates else []
            return extra + [Act("slot_not_found", {"slot": p.slot, "text": nlu.cleaned}), act]

        if p.kind == "vendor":
            choice = None
            if ents.option and 1 <= ents.option <= len(p.options):
                choice = p.options[ents.option - 1][0]
            elif ents.first("vendors") and [ents.first("vendors")] in p.options:
                choice = ents.first("vendors")
            else:
                # Answer by a distinguishing word of the name, e.g. "USD" for "Bank A (USD)".
                synonyms = {"euro": "eur", "euros": "eur", "dollar": "usd", "dollars": "usd", "rupee": "inr",
                            "rupees": "inr"}
                words = {synonyms.get(w, w) for w in re.findall(r"[a-z0-9]+", nlu.cleaned.lower()) if len(w) >= 3}
                hits = [o[0] for o in p.options
                        if words & set(re.findall(r"[a-z0-9]+", self.repo.vendor_name(o[0]).lower()))]
                common = set.intersection(*[set(re.findall(r"[a-z0-9]+", self.repo.vendor_name(o[0]).lower()))
                                            for o in p.options])
                if len(hits) == 1 and not (words <= common):
                    choice = hits[0]
            if choice:
                state.set_slot("vendor", choice, "vendor clarified")
                state.pending = None
                return self._run_task(p.intent or "outstanding_balance", None, state, merge=False)
            if new_task:
                state.pending = None
                return None
            return [Act("clarify_vendor", {"candidates": [(o[0], self.repo.vendor_name(o[0])) for o in p.options]})]

        if p.kind == "confirm":
            if nlu.intent == "affirm":
                act = self._apply_resolution(state, p.payment_id, p.options[0], as_of, "confirmed")
                state.pending = None
                return [act] + self._ask_next_ambiguity(state, as_of, self._vendor_filter(state))
            if nlu.intent == "deny":
                act = self._apply_resolution(state, p.payment_id, [], as_of, "rejected")
                state.pending = None
                return [act] + self._ask_next_ambiguity(state, as_of, self._vendor_filter(state))
            if new_task or nlu.intent in ("correction", "followup", "help", "greet", "goodbye"):
                state.pending = None
                return None
            return [Act("reask_confirm", {"payment_id": p.payment_id})]

        if p.kind == "choose":
            choice = None
            if ents.payment_ids and ents.first("payment_ids") != p.payment_id:
                state.pending = None            # user is talking about a different payment
                return None
            if ents.option is not None:
                idx = len(p.options) if ents.option == -1 else ents.option
                if 1 <= idx <= len(p.options):
                    choice = p.options[idx - 1]
                else:
                    return [Act("error", {"code": "invalid_option", "value": ents.option, "count": len(p.options)})]
            elif ents.invoice_ids:
                wanted = [v.value for v in ents.invoice_ids if not v.negated]
                matches = [g for g in p.options if wanted and set(wanted) == set(g)]
                if matches:
                    choice = matches[0]
                elif len(nlu.cleaned.split()) <= 3:   # a bare id that is not one of the options
                    return [Act("error", {"code": "not_an_option", "value": ", ".join(wanted),
                                          "options": p.options})]
                else:                                 # a new question about another invoice
                    state.pending = None
                    return None
            elif nlu.intent == "deny":
                act = self._apply_resolution(state, p.payment_id, [], as_of, "rejected")
                state.pending = None
                return [act] + self._ask_next_ambiguity(state, as_of, self._vendor_filter(state))
            if choice:
                act = self._apply_resolution(state, p.payment_id, list(choice), as_of, "chosen")
                state.pending = None
                return [act] + self._ask_next_ambiguity(state, as_of, self._vendor_filter(state))
            if new_task or nlu.intent in ("correction", "followup", "help", "greet", "goodbye"):
                state.pending = None
                return None
            return [Act("reask_choose", {"payment_id": p.payment_id, "count": len(p.options)})]
        return None

    # =====================================================================
    def _handle_correction(self, nlu: NLUResult, state: DialogueState) -> list[Act]:
        ents = nlu.entities
        # "Actually PAY-5004 is for INV-1007" corrects a match decision.
        if ents.payment_ids and ents.invoice_ids:
            return self._run_task("manual_match", nlu, state)
        if not state.last_task:
            return [Act("nothing_to_correct")]
        old = dict(state.slots)
        errors = self._merge_entities(nlu, state, f"turn {state.turn}: correction")
        if errors:
            if errors[0].type == "clarify_vendor":
                state.pending = Pending(kind="vendor", intent=state.last_task["intent"],
                                        options=[[c] for c in errors[0].data["candidates"]])
                return [Act("clarify_vendor", {"candidates": [(c, self.repo.vendor_name(c)) for c in errors[0].data["candidates"]]})]
            return errors
        changes = [(k, old.get(k), state.slots.get(k)) for k in state.slots if old.get(k) != state.slots.get(k)]
        if not changes:
            return [Act("nothing_to_correct", {"same": True})]
        intent = state.last_task["intent"]
        changed = {k for k, _, _ in changes}
        if "invoice_id" in changed:       # "not INV-1015 but INV-1017" -> look up that invoice
            intent = "invoice_status"
        elif intent == "manual_match":
            intent = "outstanding_balance"
        return [Act("correction_applied", {"changes": changes, "intent": intent})] + \
            self._run_task(intent, None, state, merge=False)

    def _handle_followup(self, nlu: NLUResult, state: DialogueState) -> list[Act]:
        if not state.last_task:
            guessed = self._guess_from_entities(nlu, state)
            return self._run_task(guessed, nlu, state) if guessed else [Act("not_understood", {"alternatives": []})]
        intent = state.last_task["intent"]
        if intent == "manual_match":
            intent = "invoice_status"
        if intent == "invoice_status" and not nlu.entities.invoice_ids:
            intent = "outstanding_balance"     # "and for Globex?" after a status check
        return self._run_task(intent, nlu, state)

    @staticmethod
    def _guess_from_entities(nlu: NLUResult, state: DialogueState) -> str | None:
        ents = nlu.entities
        if ents.payment_ids and ents.invoice_ids:
            return "manual_match"
        if ents.invoice_ids:
            return "invoice_status"
        if ents.payment_ids:
            return "payment_lookup"
        if ents.vendors or ents.dates:
            return state.last_task["intent"] if state.last_task else "outstanding_balance"
        return None
