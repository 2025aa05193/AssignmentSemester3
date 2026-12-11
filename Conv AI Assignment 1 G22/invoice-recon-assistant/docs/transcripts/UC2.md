# UC2 - Reconcile one vendor and carry context

Session `transcript-UC2`, today fixed at 2026-11-30.

**User (1):** Reconcile Stark Packaging

<sub>intent `reconcile` (0.98, ml) · acts `reconcile_summary` · 7 ms</sub>

**Assistant:**

Reconciliation for **Stark Packaging Co** as of 30 Nov 2026:

| Vendor | Invoices | Invoiced | Paid | Outstanding | Overdue | To review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stark Packaging Co | 9 | ₹1,19,050.00 | ₹72,149.50 | ₹46,900.00 | ₹19,300.00 | 0 |

Matched payments:
- PAY-5014 → INV-1022: ₹26,000.00 (payment reference quotes the invoice number)
- PAY-5015 → INV-1023: ₹9,999.50 (same vendor and same amount)
- PAY-5016 → INV-1024: ₹8,750.00 (payment reference quotes the invoice number)
- PAY-5018 → INV-1026: ₹6,400.00 (payment reference quotes the invoice number)
- PAY-5019 → INV-1027: ₹21,000.00 (payment reference quotes the invoice number)

Needs attention: possible duplicate/over-payment: PAY-5017 (₹8,750.00).

---

**User (2):** which ones are overdue?

<sub>intent `overdue_invoices` (0.93, ml) · acts `balance` · 10 ms</sub>

**Assistant:**

Overdue invoices for **Stark Packaging Co** as of 30 Nov 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1025 | Stark Packaging Co | 22 Oct 2026 | ₹19,300.00 | Overdue, 39 days late |

**Total: ₹19,300.00** across 1 invoice(s).

---

**User (3):** and for Initech?

<sub>intent `followup` (1.00, rule) · acts `balance` · 5 ms</sub>

**Assistant:**

Overdue invoices for **Initech Software Services** as of 30 Nov 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1013 | Initech Software Services | 02 Nov 2026 | ₹20,000.00 | Overdue, 28 days late |

**Total: ₹20,000.00** across 1 invoice(s).

---
