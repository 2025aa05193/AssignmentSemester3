"""Read-only access to the synthetic vendors, invoices and payments.

Owner: Member 3 (reconciliation engine).

The repository validates the CSV files once at load time so that the rest of the
system can rely on clean, typed records (dates are `date`, amounts are `float`).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path


class DataValidationError(ValueError):
    """Raised when a data file is missing a column or holds an invalid value."""


@dataclass(frozen=True)
class Vendor:
    vendor_id: str
    name: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    vendor_id: str
    invoice_date: date
    due_date: date
    amount: float
    currency: str
    description: str


@dataclass(frozen=True)
class Payment:
    payment_id: str
    vendor_id: str
    payment_date: date
    amount: float
    currency: str
    reference: str
    method: str


def _read(path: Path, required: list[str]) -> list[dict[str, str]]:
    if not path.exists():
        raise DataValidationError(f"Data file not found: {path}")
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise DataValidationError(f"{path.name} is missing columns: {missing}")
        return list(reader)


def _parse_date(value: str, where: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise DataValidationError(f"Invalid date '{value}' in {where}") from exc


def _parse_amount(value: str, where: str) -> float:
    try:
        amount = float(value)
    except ValueError as exc:
        raise DataValidationError(f"Invalid amount '{value}' in {where}") from exc
    if amount <= 0:
        raise DataValidationError(f"Amount must be positive in {where}")
    return amount


class Repository:
    """In-memory store loaded from CSV files."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.vendors: dict[str, Vendor] = {}
        self.invoices: dict[str, Invoice] = {}
        self.payments: dict[str, Payment] = {}
        self._load()

    def _load(self) -> None:
        for row in _read(self.data_dir / "vendors.csv", ["vendor_id", "name", "aliases"]):
            aliases = tuple(a.strip().lower() for a in row["aliases"].split("|") if a.strip())
            self.vendors[row["vendor_id"]] = Vendor(row["vendor_id"], row["name"], aliases)

        for row in _read(self.data_dir / "invoices.csv",
                         ["invoice_id", "vendor_id", "invoice_date", "due_date", "amount", "currency"]):
            where = f"invoices.csv ({row['invoice_id']})"
            if row["vendor_id"] not in self.vendors:
                raise DataValidationError(f"Unknown vendor {row['vendor_id']} in {where}")
            self.invoices[row["invoice_id"]] = Invoice(
                row["invoice_id"], row["vendor_id"], _parse_date(row["invoice_date"], where),
                _parse_date(row["due_date"], where), _parse_amount(row["amount"], where),
                row["currency"], row.get("description", ""))

        for row in _read(self.data_dir / "payments.csv",
                         ["payment_id", "vendor_id", "payment_date", "amount", "reference"]):
            where = f"payments.csv ({row['payment_id']})"
            if row["vendor_id"] not in self.vendors:
                raise DataValidationError(f"Unknown vendor {row['vendor_id']} in {where}")
            self.payments[row["payment_id"]] = Payment(
                row["payment_id"], row["vendor_id"], _parse_date(row["payment_date"], where),
                _parse_amount(row["amount"], where), row.get("currency", "INR"),
                row["reference"], row.get("method", ""))

    # ---- queries -------------------------------------------------------
    def vendor_name(self, vendor_id: str) -> str:
        return self.vendors[vendor_id].name

    def invoices_for(self, vendor_id: str | None = None) -> list[Invoice]:
        items = [i for i in self.invoices.values() if vendor_id is None or i.vendor_id == vendor_id]
        return sorted(items, key=lambda i: (i.invoice_date, i.invoice_id))

    def payments_for(self, vendor_id: str | None = None) -> list[Payment]:
        items = [p for p in self.payments.values() if vendor_id is None or p.vendor_id == vendor_id]
        return sorted(items, key=lambda p: (p.payment_date, p.payment_id))
