from datetime import date
from decimal import Decimal

import pytest

from invoice_app import register
from invoice_app.checks import money, parse_date, run_checks, verdict
from invoice_app.extract import Invoice, check_upload

TODAY = date(2026, 12, 16)
TEXT = "Northgate Stationery Ltd INV-1001 03/11/2026 370.00 90.00 92.00 552.00 sort 20-11-33 41872236"


def make(**changes):
    base = dict(document_type="invoice", vendor_name="Northgate Stationery Ltd", invoice_number="INV-1001",
                invoice_date="03/11/2026", due_date="03/12/2026", currency="GBP", subtotal="460.00",
                vat_amount="92.00", total="552.00", sort_code="20-11-33", account_number="41872236",
                line_items=[{"quantity": "20", "unit_price": "18.50", "amount": "370.00"},
                            {"quantity": "40", "unit_price": "2.25", "amount": "90.00"}])
    return Invoice(**{**base, **changes})


def codes(inv, **kw):
    return {f.code for f in run_checks(inv, kw.pop("text", TEXT), today=TODAY, **kw)}


@pytest.mark.parametrize("text,value", [
    ("£1,234.50", "1234.50"), ("1.234,50 €", "1234.50"), ("12,50", "12.50"), ("1,250", "1250"),
    ("(22.50)", "-22.50"), ("-4.50", "-4.50"), ("£552.00.", "552.00"), ("abc", None), (None, None)])
def test_money(text, value):
    assert money(text) == (None if value is None else Decimal(value))


def test_dates():
    assert parse_date("03/11/2026") == (date(2026, 11, 3), True)
    assert parse_date("3rd November 2026") == (date(2026, 11, 3), False)
    assert parse_date("11/25/2026") == (date(2026, 11, 25), True)
    assert parse_date("31/02/2026") == (None, False)


def test_clean_invoice_passes():
    assert verdict(run_checks(make(), TEXT, today=TODAY)) == "OK"


@pytest.mark.parametrize("change,code", [
    (dict(total="600.00"), "total_maths"),
    (dict(subtotal="500.00"), "lines_sum"),
    (dict(invoice_number=None), "missing"),
    (dict(document_type="credit_note"), "credit_note"),
    (dict(warnings_on_document=["PAID stamp"]), "marked_paid"),
    (dict(invoice_date="04/05/2026"), "ambiguous_date"),
    (dict(total="12,000.00"), "high_value"),
])
def test_problems_are_flagged(change, code):
    assert code in codes(make(**change))


def test_value_not_in_document_is_flagged():
    assert "not_in_text" in codes(make(invoice_number="INV-1007"))


def test_scan_never_passes_silently():
    assert "no_text_layer" in codes(make(), text="")


def approve(db, inv, **kw):
    kw = {"text": TEXT, "file_hash": "a", "user": "Sam", "today": TODAY, **kw}
    register.approve(db, inv, inv, **kw)


def test_cannot_approve_twice_even_if_reformatted():
    db = register.connect(":memory:")
    approve(db, make())
    again = make(vendor_name="NORTHGATE STATIONERY LIMITED", invoice_number="inv 1001")
    assert "duplicate" in codes(again, history=register.history(db))
    with pytest.raises(ValueError, match="Already approved"):
        approve(db, again, file_hash="b", checked=True, reason="override attempt")


def test_changed_bank_details_need_a_reason():
    db = register.connect(":memory:")
    approve(db, make())
    changed = make(invoice_number="INV-1042", account_number="99034410")
    assert "bank_changed" in codes(changed, history=register.history(db))
    with pytest.raises(ValueError, match="reason"):
        approve(db, changed, file_hash="b", checked=True)
    approve(db, changed, file_hash="b", checked=True, reason="Phoned supplier on known number")


def test_name_is_required():
    with pytest.raises(ValueError, match="name"):
        approve(register.connect(":memory:"), make(), user=" ")


def test_upload_type_is_checked_by_content():
    with pytest.raises(ValueError):
        check_upload("invoice.pdf", b"not really a pdf")


@pytest.mark.parametrize("note,blocked", [
    ("PAID stamp", True), ("Paid in full", True), ("Paid by BACS 02/11", True), ("Payment to be paid by 3 Dec", False), ("Invoice to be paid within 30 days", False),
    ("Unpaid balance", False), ("Marked PAID 02/11", True)])
def test_paid_wording(note, blocked):
    assert ("marked_paid" in codes(make(warnings_on_document=[note]))) is blocked
