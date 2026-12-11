# UC3 - Resolve ambiguous and combined payments

Session `transcript-UC3`, today fixed at 2026-11-30.

**User (1):** Reconcile my invoices

<sub>intent `reconcile` (0.93, ml) · acts `ask_slot` · 1 ms</sub>

**Assistant:**

Which vendor should I reconcile? You can also say **all vendors**.
Vendors: Acme Supplies Pvt Ltd, Globex Logistics, Initech Software Services, Initrode Office Furniture, Umbrella Facility Management, Stark Packaging Co.

---

**User (2):** Globex

<sub>intent `outstanding_balance` (0.44, ml_low_confidence) · acts `reconcile_summary, ask_choose` · 2 ms</sub>

**Assistant:**

Reconciliation for **Globex Logistics** as of 30 Nov 2026:

| Vendor | Invoices | Invoiced | Paid | Outstanding | Overdue | To review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Globex Logistics | 5 | ₹1,01,500.00 | ₹0.00 | ₹1,01,500.00 | ₹92,000.00 | 4 |

Needs attention: 2 payment(s) need your decision.

Payment **PAY-5004** of ₹15,000.00 on 10 Oct 2026 (reference "Globex freight") could pay more than one invoice:
1. **INV-1006** (Freight Mumbai-Pune, 08 Sep 2026, ₹15,000.00)
2. **INV-1007** (Freight Pune-Nashik, 15 Sep 2026, ₹15,000.00)

Which one is it? Reply with the option number or invoice number, or **none**.

(1 more after this.)

---

**User (3):** the second one

<sub>intent `choose_option` (1.00, rule) · acts `resolution_applied, ask_confirm_combined` · 0 ms</sub>

**Assistant:**

Done: **PAY-5004** (₹15,000.00) → INV-1007. INV-1007 is now **paid**. Globex Logistics outstanding is now **₹86,500.00** (₹77,000.00 overdue).

Payment **PAY-5005** of ₹62,000.00 (reference "Globex Sep invoices") equals **INV-1008** (₹40,000.00) + **INV-1009** (₹22,000.00) together. Does it pay both invoices? (yes/no)

---

**User (4):** yes

<sub>intent `affirm` (1.00, rule) · acts `resolution_applied` · 0 ms</sub>

**Assistant:**

Confirmed: **PAY-5005** (₹62,000.00) → INV-1008, INV-1009. INV-1008 is now **paid**; INV-1009 is now **paid**. Globex Logistics outstanding is now **₹24,500.00** (₹15,000.00 overdue).

---

**User (5):** show outstanding for Globex

<sub>intent `outstanding_balance` (0.92, ml) · acts `balance` · 2 ms</sub>

**Assistant:**

Outstanding invoices for **Globex Logistics** as of 30 Nov 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1006 | Globex Logistics | 08 Oct 2026 | ₹15,000.00 | Overdue, 53 days late |
| INV-1010 | Globex Logistics | 12 Dec 2026 | ₹9,500.00 | Open (not yet due) |

**Total: ₹24,500.00** across 2 invoice(s).

---
