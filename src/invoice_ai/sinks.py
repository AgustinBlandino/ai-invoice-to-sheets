"""Row layout shared by the CSV output and the n8n -> Google Sheets step."""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Protocol

from .models import ProcessResult
from .validator import invoice_key

log = logging.getLogger(__name__)

INVOICE_HEADERS = [
    "Processed At", "Status", "Issues", "Vendor", "Vendor Tax ID", "Invoice #",
    "Invoice Date", "Due Date", "Currency", "Subtotal", "Tax", "Total", "Items",
    "Line Items", "Source", "File", "File Hash", "Invoice Key", "Model",
]
LINE_HEADERS = ["Invoice Key", "Invoice #", "Vendor", "Description", "Quantity", "Unit Price", "Amount"]


def _blank(x):
    return "" if x is None else x


def _items_summary(r: ProcessResult) -> str:
    if not r.invoice:
        return ""
    parts = []
    for li in r.invoice.line_items:
        qty = f"{li.quantity:g} x " if li.quantity is not None else ""
        parts.append(f"{li.description}: {qty}{li.amount:,.2f}")
    return " | ".join(parts)


def invoice_row(r: ProcessResult) -> list:
    inv = r.invoice
    return [
        r.processed_at, r.status.value, r.issue_summary,
        _blank(inv and inv.vendor_name), _blank(inv and inv.vendor_tax_id), _blank(inv and inv.invoice_number),
        _blank(inv and inv.invoice_date), _blank(inv and inv.due_date), _blank(inv and inv.currency),
        _blank(inv and inv.subtotal), _blank(inv and inv.tax_amount), _blank(inv and inv.total),
        len(inv.line_items) if inv else 0, _items_summary(r),
        r.source, r.file_name, r.file_hash, _blank(inv and invoice_key(inv)), _blank(r.model),
    ]


def invoice_row_dict(r: ProcessResult) -> dict:
    """Same row as a {column: value} dict; n8n maps it onto the sheet by column name."""
    return dict(zip(INVOICE_HEADERS, invoice_row(r)))


def line_rows(r: ProcessResult) -> list[list]:
    inv = r.invoice
    if not inv:
        return []
    key = invoice_key(inv) or ""
    return [
        [key, inv.invoice_number or "", inv.vendor_name or "", li.description,
         _blank(li.quantity), _blank(li.unit_price), li.amount]
        for li in inv.line_items
    ]


class Sink(Protocol):
    def known(self) -> tuple[set[str], set[str]]:
        """Return (invoice keys, file hashes) already stored, for duplicate checks."""
    def write(self, result: ProcessResult) -> None: ...


class CsvSink:
    """Local output: output/invoices.csv and output/line_items.csv."""

    def __init__(self, output_dir: str) -> None:
        self.dir = Path(output_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.invoices = self.dir / "invoices.csv"
        self.lines = self.dir / "line_items.csv"

    def known(self) -> tuple[set[str], set[str]]:
        keys, hashes = set(), set()
        if self.invoices.exists():
            with self.invoices.open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    if row.get("Invoice Key"):
                        keys.add(row["Invoice Key"])
                    if row.get("File Hash"):
                        hashes.add(row["File Hash"])
        return keys, hashes

    def _append(self, path: Path, headers: list[str], rows: list[list]) -> None:
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(headers)
            w.writerows(rows)

    def write(self, result: ProcessResult) -> None:
        self._append(self.invoices, INVOICE_HEADERS, [invoice_row(result)])
        self._append(self.lines, LINE_HEADERS, line_rows(result))
        log.info("Wrote %s to %s", result.file_name, self.invoices)
