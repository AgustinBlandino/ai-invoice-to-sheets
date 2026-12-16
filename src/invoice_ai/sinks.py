"""Where results go: Google Sheets in production, CSV files for local runs."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Protocol

from .models import ProcessResult
from .validator import invoice_key

log = logging.getLogger(__name__)

INVOICE_HEADERS = [
    "Processed At", "Status", "Issues", "Vendor", "Vendor Tax ID", "Invoice #",
    "Invoice Date", "Due Date", "Currency", "Subtotal", "Tax", "Total", "Items",
    "Source", "File", "File Hash", "Invoice Key", "Model",
]
LINE_HEADERS = ["Invoice Key", "Invoice #", "Vendor", "Description", "Quantity", "Unit Price", "Amount"]


def invoice_row(r: ProcessResult) -> list:
    inv = r.invoice
    def v(x):
        return "" if x is None else x
    return [
        r.processed_at, r.status.value, r.issue_summary,
        v(inv and inv.vendor_name), v(inv and inv.vendor_tax_id), v(inv and inv.invoice_number),
        v(inv and inv.invoice_date), v(inv and inv.due_date), v(inv and inv.currency),
        v(inv and inv.subtotal), v(inv and inv.tax_amount), v(inv and inv.total),
        len(inv.line_items) if inv else 0,
        r.source, r.file_name, r.file_hash, v(inv and invoice_key(inv)), v(r.model),
    ]


def line_rows(r: ProcessResult) -> list[list]:
    inv = r.invoice
    if not inv:
        return []
    key = invoice_key(inv) or ""
    return [
        [key, inv.invoice_number or "", inv.vendor_name or "", li.description,
         "" if li.quantity is None else li.quantity,
         "" if li.unit_price is None else li.unit_price, li.amount]
        for li in inv.line_items
    ]


class Sink(Protocol):
    def known(self) -> tuple[set[str], set[str]]:
        """Return (invoice keys, file hashes) already stored, for duplicate checks."""
    def write(self, result: ProcessResult) -> None: ...


class CsvSink:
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


class GoogleSheetsSink:
    """Appends rows with a Google service account. Share the sheet with the account's email."""

    def __init__(self, service_account_file: str, sheet_id: str,
                 invoices_ws: str = "Invoices", lines_ws: str = "Line Items",
                 service_account_json: str = "") -> None:
        import gspread  # imported here so CSV-only runs don't need Google credentials

        if not sheet_id:
            raise ValueError("GOOGLE_SHEET_ID is not set.")
        if service_account_json:  # whole key as an env var, for hosts like Railway
            gc = gspread.service_account_from_dict(json.loads(service_account_json))
        else:
            gc = gspread.service_account(filename=service_account_file)
        self.book = gc.open_by_key(sheet_id)
        self.invoices = self._worksheet(invoices_ws, INVOICE_HEADERS)
        self.lines = self._worksheet(lines_ws, LINE_HEADERS)

    def _worksheet(self, title: str, headers: list[str]):
        import gspread

        try:
            ws = self.book.worksheet(title)
        except gspread.WorksheetNotFound:
            ws = self.book.add_worksheet(title=title, rows=1000, cols=len(headers))
        if ws.row_values(1) != headers:
            ws.update([headers], "A1")
            ws.freeze(rows=1)
        return ws

    def known(self) -> tuple[set[str], set[str]]:
        records = self.invoices.get_all_records()
        keys = {str(r["Invoice Key"]) for r in records if r.get("Invoice Key")}
        hashes = {str(r["File Hash"]) for r in records if r.get("File Hash")}
        return keys, hashes

    def write(self, result: ProcessResult) -> None:
        self.invoices.append_row(invoice_row(result), value_input_option="USER_ENTERED")
        rows = line_rows(result)
        if rows:
            self.lines.append_rows(rows, value_input_option="USER_ENTERED")
        log.info("Wrote %s to Google Sheet", result.file_name)
