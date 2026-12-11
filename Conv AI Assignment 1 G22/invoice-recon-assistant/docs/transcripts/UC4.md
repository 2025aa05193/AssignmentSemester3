# UC4 - Outstanding report as of a date, follow-up and export

Session `transcript-UC4`, today fixed at 2026-11-30.

**User (1):** What do we owe in total as of 31 Oct 2026?

<sub>intent `outstanding_balance` (0.85, ml) · acts `balance` · 13 ms</sub>

**Assistant:**

Outstanding invoices for **all vendors** as of 31 Oct 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1015 | Initrode Office Furniture | 05 Oct 2026 | ₹64,000.00 | Overdue, 26 days late |
| INV-1006 | Globex Logistics | 08 Oct 2026 | ₹15,000.00 | Pending your review, 23 days late |
| INV-1007 | Globex Logistics | 15 Oct 2026 | ₹15,000.00 | Pending your review, 16 days late |
| INV-1008 | Globex Logistics | 18 Oct 2026 | ₹40,000.00 | Pending your review, 13 days late |
| INV-1003 | Acme Supplies Pvt Ltd | 20 Oct 2026 | ₹8,000.00 | Overdue, 11 days late |
| INV-1025 | Stark Packaging Co | 22 Oct 2026 | ₹19,300.00 | Overdue, 9 days late |
| INV-1009 | Globex Logistics | 25 Oct 2026 | ₹22,000.00 | Pending your review, 6 days late |
| INV-1004 | Acme Supplies Pvt Ltd | 31 Oct 2026 | ₹12,400.00 | Open (not yet due) |
| INV-1013 | Initech Software Services | 02 Nov 2026 | ₹20,000.00 | Open (not yet due) |
| INV-1026 | Stark Packaging Co | 05 Nov 2026 | ₹6,400.00 | Open (not yet due) |
| INV-1014 | Initech Software Services | 17 Nov 2026 | ₹5,600.00 | Open (not yet due) |
| INV-1027 | Stark Packaging Co | 19 Nov 2026 | ₹21,000.00 | Open (not yet due) |
| INV-1019 | Umbrella Facility Management | 29 Nov 2026 | ₹11,800.00 | Open (not yet due) |

**Total: ₹2,60,500.00** across 13 invoice(s). 4 of them may already be paid - say **show review queue** to confirm.

---

**User (2):** and for Acme?

<sub>intent `followup` (1.00, rule) · acts `balance` · 3 ms</sub>

**Assistant:**

Outstanding invoices for **Acme Supplies Pvt Ltd** as of 31 Oct 2026:

| Invoice | Vendor | Due | Outstanding | Status |
| --- | --- | --- | ---: | --- |
| INV-1003 | Acme Supplies Pvt Ltd | 20 Oct 2026 | ₹8,000.00 | Overdue, 11 days late |
| INV-1004 | Acme Supplies Pvt Ltd | 31 Oct 2026 | ₹12,400.00 | Open (not yet due) |

**Total: ₹20,400.00** across 2 invoice(s).

---

**User (3):** export the report

<sub>intent `export_report` (0.94, ml) · acts `export` · 12 ms</sub>

**Assistant:**

Exported 4 invoice rows for Acme Supplies Pvt Ltd as of 31 Oct 2026 to `reconciliation_transcri_V001_2026-10-31.csv` (in the `output/` folder). Use the **Download** button in the sidebar.

---
