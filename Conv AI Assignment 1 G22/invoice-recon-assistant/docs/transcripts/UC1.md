# UC1 - Invoice status with a missing invoice number

Session `transcript-UC1`, today fixed at 2026-11-30.

**User (1):** Is my invoice paid?

<sub>intent `invoice_status` (0.90, ml) · acts `ask_slot` · 6 ms</sub>

**Assistant:**

Which invoice should I check? Please give the invoice number, e.g. **INV-1012**.

---

**User (2):** inv 1003

<sub>intent `invoice_status` (0.95, ml) · acts `invoice_status` · 10 ms</sub>

**Assistant:**

**INV-1003** from Acme Supplies Pvt Ltd (Pantry supplies) - **Overdue** as of 30 Nov 2026.
- Amount: ₹18,000.00 · Paid: ₹10,000.00 · Outstanding: **₹8,000.00**
- Invoice date 20 Sep 2026, due 20 Oct 2026 (41 days overdue)
- Matched payments: PAY-5003 (part payment quoting the invoice number)

---

**User (3):** what about the overdue ones?

<sub>intent `overdue_invoices` (0.73, ml) · acts `balance` · 11 ms</sub>

**Assistant:**

Overdue invoices for **Acme Supplies Pvt Ltd** as of 30 Nov 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1003 | Acme Supplies Pvt Ltd | 20 Oct 2026 | ₹8,000.00 | Overdue, 41 days late |
| INV-1004 | Acme Supplies Pvt Ltd | 31 Oct 2026 | ₹12,400.00 | Overdue, 30 days late |

**Total: ₹20,400.00** across 2 invoice(s).

---
