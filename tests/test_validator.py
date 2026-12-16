from datetime import date

from conftest import load_expected
from invoice_ai.models import InvoiceData, LineItem
from invoice_ai.validator import invoice_key, validate

TODAY = date(2026, 12, 16)


def codes(issues):
    return {i.code for i in issues}


def make(**overrides) -> InvoiceData:
    data = dict(
        is_invoice=True, vendor_name="Acme", vendor_tax_id=None, invoice_number="A-1",
        invoice_date="2026-12-01", due_date=None, currency="USD",
        line_items=[LineItem(description="Widget", quantity=2, unit_price=50, amount=100)],
        subtotal=100.0, tax_amount=10.0, total=110.0, prices_include_tax=False, notes=None,
    )
    data.update(overrides)
    return InvoiceData(**data)


def test_clean_invoice_has_no_issues():
    assert validate(make(), today=TODAY) == []


def test_sample_invoices():
    assert validate(load_expected("acme-office-supplies-INV-10482"), today=TODAY) == []
    assert validate(load_expected("distribuidora-del-sur-A-0003-00012877"), today=TODAY) == []
    assert "LINE_ITEMS_MISMATCH" in codes(validate(load_expected("northwind-logistics-NW-55310"), today=TODAY))


def test_line_items_do_not_match_subtotal():
    inv = make(subtotal=150.0, total=165.0, tax_amount=15.0)
    assert "LINE_ITEMS_MISMATCH" in codes(validate(inv, today=TODAY))


def test_subtotal_plus_tax_differs_from_total():
    assert "TOTAL_MISMATCH" in codes(validate(make(total=120.0), today=TODAY))


def test_tax_inclusive_receipt_compares_items_to_total():
    # Consumer receipts often list tax-inclusive prices and a net subtotal below them.
    inv = make(line_items=[LineItem(description="Perfume", quantity=1, unit_price=121, amount=121)],
               subtotal=100.0, tax_amount=21.0, total=121.0, prices_include_tax=True)
    assert validate(inv, today=TODAY) == []


def test_rounding_within_tolerance_is_ok():
    assert validate(make(total=110.03), today=TODAY) == []


def test_missing_fields_and_bad_dates():
    issues = codes(validate(make(vendor_name=None, invoice_date="2026-13-45", total=None), today=TODAY))
    assert {"MISSING_FIELD", "INVALID_DATE"} <= issues


def test_future_date_is_an_error_and_old_date_a_warning():
    assert "FUTURE_DATE" in codes(validate(make(invoice_date="2027-03-01"), today=TODAY))
    assert "OLD_INVOICE" in codes(validate(make(invoice_date="2024-01-01"), today=TODAY))


def test_line_math_warning():
    inv = make(line_items=[LineItem(description="Widget", quantity=3, unit_price=50, amount=100)])
    assert "LINE_MATH" in codes(validate(inv, today=TODAY))


def test_duplicate_detection_ignores_formatting():
    existing = {invoice_key(make(vendor_name="ACME", invoice_number="a 1"))}
    assert "DUPLICATE" in codes(validate(make(), existing_keys=existing, today=TODAY))


def test_not_an_invoice():
    inv = make(is_invoice=False)
    assert codes(validate(inv, today=TODAY)) == {"NOT_AN_INVOICE"}
