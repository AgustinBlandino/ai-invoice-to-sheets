"""Data models shared by the extractor, validator and sinks."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    description: str = Field(description="Item or service description as written on the invoice.")
    quantity: float | None = Field(description="Quantity, or null if not shown.")
    unit_price: float | None = Field(description="Price per unit, or null if not shown.")
    amount: float = Field(description="Line total as printed on the invoice.")


class InvoiceData(BaseModel):
    """What Claude extracts from one document. Amounts are plain numbers (no symbols)."""

    is_invoice: bool = Field(description="False if the document is not an invoice, bill or receipt.")
    vendor_name: str | None = Field(description="Company that issued the invoice.")
    vendor_tax_id: str | None = Field(description="Vendor tax ID (EIN, VAT, CUIT, RFC...) if present.")
    invoice_number: str | None = Field(description="Invoice number exactly as printed.")
    invoice_date: str | None = Field(description="Issue date in YYYY-MM-DD format.")
    due_date: str | None = Field(description="Payment due date in YYYY-MM-DD format, or null.")
    currency: str | None = Field(description="ISO 4217 code, e.g. USD, EUR, ARS.")
    line_items: list[LineItem]
    subtotal: float | None = Field(description="Amount before tax, or null if not shown.")
    tax_amount: float | None = Field(description="Total tax shown on the invoice, or null.")
    total: float | None = Field(description="Grand total to pay.")
    prices_include_tax: bool = Field(
        description="True if line item amounts already include tax (common in consumer receipts)."
    )
    notes: str | None = Field(description="Anything unclear or unreadable, in one short sentence. Null if none.")


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


class Issue(BaseModel):
    code: str
    severity: Severity
    message: str


class Status(str, Enum):
    OK = "OK"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    FAILED = "FAILED"


class ProcessResult(BaseModel):
    """Outcome of processing one document end to end."""

    file_name: str
    file_hash: str
    source: str
    status: Status
    issues: list[Issue] = []
    invoice: InvoiceData | None = None
    model: str | None = None
    processed_at: str
    written: bool = False

    @property
    def issue_summary(self) -> str:
        return "; ".join(f"[{i.severity.value}] {i.message}" for i in self.issues)
