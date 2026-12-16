"""Business rules that decide whether an extracted invoice can be trusted.

Claude reads the document; this module checks the numbers in plain code, so a
wrong total or a duplicate never slips into the sheet silently.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from .models import InvoiceData, Issue, Severity


def invoice_key(invoice: InvoiceData) -> str | None:
    """Stable key used for duplicate detection: vendor (tax id or name) + invoice number."""
    if not invoice.invoice_number:
        return None
    vendor = invoice.vendor_tax_id or invoice.vendor_name or ""
    vendor = re.sub(r"[^a-z0-9]", "", vendor.lower())
    number = re.sub(r"[^a-z0-9]", "", invoice.invoice_number.lower())
    return f"{vendor}|{number}" if vendor else number


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _close(a: float, b: float, tolerance: float) -> bool:
    return abs(a - b) <= tolerance


def _money(value: float) -> str:
    return f"{value:,.2f}"


def validate(
    invoice: InvoiceData,
    *,
    existing_keys: set[str] | None = None,
    tolerance: float = 0.05,
    max_age_days: int = 365,
    today: date | None = None,
) -> list[Issue]:
    issues: list[Issue] = []

    def error(code: str, msg: str) -> None:
        issues.append(Issue(code=code, severity=Severity.ERROR, message=msg))

    def warn(code: str, msg: str) -> None:
        issues.append(Issue(code=code, severity=Severity.WARNING, message=msg))

    if not invoice.is_invoice:
        error("NOT_AN_INVOICE", "Document does not look like an invoice.")
        return issues

    # Required fields
    for field_name, label in (
        ("vendor_name", "vendor"),
        ("invoice_number", "invoice number"),
        ("invoice_date", "invoice date"),
        ("total", "total"),
    ):
        if getattr(invoice, field_name) in (None, ""):
            error("MISSING_FIELD", f"Missing {label}.")

    # Dates
    today = today or date.today()
    issued = _parse_date(invoice.invoice_date)
    if invoice.invoice_date and issued is None:
        error("INVALID_DATE", f"Invoice date {invoice.invoice_date!r} is not a valid date.")
    if issued:
        if issued > today:
            error("FUTURE_DATE", f"Invoice date {issued} is in the future.")
        elif issued < today - timedelta(days=max_age_days):
            warn("OLD_INVOICE", f"Invoice date {issued} is more than {max_age_days} days old.")
    due = _parse_date(invoice.due_date)
    if issued and due and due < issued:
        warn("DUE_BEFORE_ISSUE", f"Due date {due} is before the invoice date {issued}.")

    # Amounts
    total = invoice.total
    if total is not None and total <= 0:
        error("NON_POSITIVE_TOTAL", f"Total is {_money(total)}.")

    tol = max(tolerance, abs(total or 0) * 0.0005)  # 0.05% for rounding on large invoices
    items_sum = round(sum(item.amount for item in invoice.line_items), 2)

    if not invoice.line_items:
        warn("NO_LINE_ITEMS", "No line items found.")
    elif total is not None:
        if invoice.prices_include_tax or invoice.subtotal is None:
            target, label = total, "total"
        else:
            target, label = invoice.subtotal, "subtotal"
        if not _close(items_sum, target, tol):
            error(
                "LINE_ITEMS_MISMATCH",
                f"Line items add up to {_money(items_sum)} but the {label} says {_money(target)} "
                f"(difference {_money(target - items_sum)}).",
            )

    for item in invoice.line_items:
        if item.quantity is not None and item.unit_price is not None:
            expected = round(item.quantity * item.unit_price, 2)
            if not _close(expected, item.amount, tol):
                warn(
                    "LINE_MATH",
                    f"'{item.description[:40]}': {item.quantity:g} x {_money(item.unit_price)} "
                    f"= {_money(expected)}, but the line says {_money(item.amount)}.",
                )

    if (
        total is not None
        and invoice.subtotal is not None
        and invoice.tax_amount is not None
        and not _close(invoice.subtotal + invoice.tax_amount, total, tol)
    ):
        error(
            "TOTAL_MISMATCH",
            f"Subtotal {_money(invoice.subtotal)} + tax {_money(invoice.tax_amount)} "
            f"= {_money(invoice.subtotal + invoice.tax_amount)}, but the total says {_money(total)}.",
        )

    # Duplicates
    key = invoice_key(invoice)
    if key and existing_keys and key in existing_keys:
        error("DUPLICATE", f"Invoice {invoice.invoice_number} from {invoice.vendor_name} was already recorded.")

    if invoice.notes:
        warn("EXTRACTION_NOTE", f"Extractor note: {invoice.notes}")

    return issues
