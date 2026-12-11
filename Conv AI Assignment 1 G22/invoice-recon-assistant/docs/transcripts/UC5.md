# UC5 - User corrections to vendor, date and a match decision

Session `transcript-UC5`, today fixed at 2026-11-30.

**User (1):** How much do we owe Initech as of 31 Oct 2026?

<sub>intent `outstanding_balance` (0.93, ml) · acts `balance` · 9 ms</sub>

**Assistant:**

Outstanding invoices for **Initech Software Services** as of 31 Oct 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1013 | Initech Software Services | 02 Nov 2026 | ₹20,000.00 | Open (not yet due) |
| INV-1014 | Initech Software Services | 17 Nov 2026 | ₹5,600.00 | Open (not yet due) |

**Total: ₹25,600.00** across 2 invoice(s).

---

**User (2):** sorry, I meant Initrode

<sub>intent `correction` (1.00, rule) · acts `correction_applied, balance` · 8 ms</sub>

**Assistant:**

Got it, I've changed the vendor Initech Software Services → **Initrode Office Furniture**.

Outstanding invoices for **Initrode Office Furniture** as of 31 Oct 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1015 | Initrode Office Furniture | 05 Oct 2026 | ₹64,000.00 | Overdue, 26 days late |

**Total: ₹64,000.00** across 1 invoice(s).

---

**User (3):** use 30 Nov 2026 instead

<sub>intent `correction` (1.00, rule) · acts `correction_applied, balance` · 5 ms</sub>

**Assistant:**

Got it, I've changed the as-of date 31 Oct 2026 → **30 Nov 2026**.

Outstanding invoices for **Initrode Office Furniture** as of 30 Nov 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1015 | Initrode Office Furniture | 05 Oct 2026 | ₹64,000.00 | Overdue, 56 days late |
| INV-1017 | Initrode Office Furniture | 14 Dec 2026 | ₹14,250.00 | Open (not yet due) |

**Total: ₹78,250.00** across 2 invoice(s).

---

**User (4):** what needs my review

<sub>intent `review_queue` (0.88, ml) · acts `review_queue, ask_choose` · 13 ms</sub>

**Assistant:**

Nothing needs your review for Initrode Office Furniture, but across all vendors 2 payment(s) need your decision. Let's go through them.

Payment **PAY-5004** of ₹15,000.00 on 10 Oct 2026 (reference "Globex freight") could pay more than one invoice:
1. **INV-1006** (Freight Mumbai-Pune, 08 Sep 2026, ₹15,000.00)
2. **INV-1007** (Freight Pune-Nashik, 15 Sep 2026, ₹15,000.00)

Which one is it? Reply with the option number or invoice number, or **none**.

(1 more after this.)

---

**User (5):** INV-1006

<sub>intent `invoice_status` (0.95, ml) · acts `resolution_applied, ask_confirm_combined` · 7 ms</sub>

**Assistant:**

Done: **PAY-5004** (₹15,000.00) → INV-1006. INV-1006 is now **paid**. Globex Logistics outstanding is now **₹86,500.00** (₹77,000.00 overdue).

Payment **PAY-5005** of ₹62,000.00 (reference "Globex Sep invoices") equals **INV-1008** (₹40,000.00) + **INV-1009** (₹22,000.00) together. Does it pay both invoices? (yes/no)

---

**User (6):** actually PAY-5004 is for INV-1007

<sub>intent `correction` (1.00, rule) · acts `resolution_applied` · 4 ms</sub>

**Assistant:**

Updated your earlier decision (it was INV-1006). Recorded: **PAY-5004** (₹15,000.00) → INV-1007. INV-1007 is now **paid**. Globex Logistics outstanding is now **₹86,500.00** (₹77,000.00 overdue).

---
