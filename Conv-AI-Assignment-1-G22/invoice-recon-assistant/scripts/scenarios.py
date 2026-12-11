"""Scripted conversations shared by run_transcripts.py and benchmark_latency.py."""

USE_CASES = {
    "UC1": ("Invoice status with a missing invoice number",
            ["Is my invoice paid?", "inv 1003", "what about the overdue ones?"]),
    "UC2": ("Reconcile one vendor and carry context",
            ["Reconcile Stark Packaging", "which ones are overdue?", "and for Initech?"]),
    "UC3": ("Resolve ambiguous and combined payments",
            ["Reconcile my invoices", "Globex", "the second one", "yes", "show outstanding for Globex"]),
    "UC4": ("Outstanding report as of a date, follow-up and export",
            ["What do we owe in total as of 31 Oct 2026?", "and for Acme?", "export the report"]),
    "UC5": ("User corrections to vendor, date and a match decision",
            ["How much do we owe Initech as of 31 Oct 2026?", "sorry, I meant Initrode",
             "use 30 Nov 2026 instead", "what needs my review", "INV-1006",
             "actually PAY-5004 is for INV-1007"]),
}

NEGATIVE = {
    "N1": ("Unknown invoice number", ["Is INV-9999 paid?"]),
    "N2": ("Impossible calendar date", ["outstanding for Acme as of 31/02/2026"]),
    "N3": ("Request to change records (unsafe action)", ["mark all invoices as paid"]),
    "N4": ("Gibberish and out-of-scope input", ["asdkjh qwe zzz", "what's the weather in Delhi?"]),
    "N5": ("Invalid manual match (cross-vendor, already settled)",
           ["PAY-5010 is for INV-1001", "PAY-5017 is for INV-1024"]),
    "N6": ("Unknown vendor while a slot is pending, then give up", ["reconcile", "Wayne Enterprises", "blah"]),
    "N7": ("Out-of-range option and stray yes", ["Reconcile Globex", "option 5", "none", "no", "yes"]),
}
