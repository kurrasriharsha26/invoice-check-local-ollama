"""Plain-code checks that decide what a clerk can trust. No AI in this file."""
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

STOP, REVIEW, OK = "STOP", "REVIEW", "OK"
TOLERANCE = Decimal("0.02")      # allows penny rounding
HIGH_VALUE = Decimal("10000")    # assumption: ask the council for their limit
# "PAID" or "paid in full", not "unpaid", "to be paid" or "paid within 30 days"
PAID = re.compile(r"(?<!be )\bpaid\b(?! (within|in \d))", re.I)


@dataclass
class Flag:
    level: str    # STOP or REVIEW
    code: str
    message: str


def money(text):
    """'£1,234.50', '1.234,50 €', '(20.00)' -> Decimal. None if not a number."""
    if text is None:
        return None
    s = str(text).strip()
    negative = (s.startswith("(") and s.endswith(")")) or "-" in s or s.upper().endswith("CR")
    s = re.sub(r"[^0-9.,]", "", s).strip(".,")
    if not s:
        return None
    if "," in s and "." in s:              # whichever comes last is the decimal mark
        decimal_mark = "," if s.rfind(",") > s.rfind(".") else "."
    elif "," in s and len(s.rsplit(",", 1)[1]) != 3:
        decimal_mark = ","                 # 12,50
    else:
        decimal_mark = "."                 # 12.50, or 1,250 as thousands
    thousands = "." if decimal_mark == "," else ","
    s = s.replace(thousands, "").replace(decimal_mark, ".")
    try:
        value = Decimal(s)
    except InvalidOperation:
        return None
    return -value if negative else value


def parse_date(text):
    """Returns (date or None, ambiguous). UK day-first order is assumed."""
    if not text:
        return None, False
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", str(text).strip())
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%d-%b-%Y", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(s, fmt).date(), False
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})", s)
    if not m:
        return None, False
    a, b, year = int(m[1]), int(m[2]), int(m[3])
    year += 2000 if year < 100 else 0
    try:
        if b > 12:                         # can only be month-first
            return date(year, a, b), True
        return date(year, b, a), a <= 12 and a != b
    except ValueError:
        return None, False


def vendor_key(name):
    words = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower()).split()
    return "".join(w for w in words if w not in {"ltd", "limited", "plc", "llp", "the"})


def number_key(number):
    return re.sub(r"[^A-Z0-9]", "", (number or "").upper())


def bank_key(inv):
    return re.sub(r"[^A-Z0-9]", "", f"{inv.sort_code or ''}{inv.account_number or ''}".upper())


def _grounding(inv, text):
    """Is each key value really in the PDF's own text? Catches invented or misread values."""
    if len(text.strip()) < 30:
        return [Flag(REVIEW, "no_text_layer",
                     "Scan or photo: the AI's reading cannot be cross-checked. Compare it with the image.")]
    squashed = re.sub(r"\s", "", text).upper()
    numbers = {abs(v) for v in (money(t) for t in re.findall(r"\d[\d.,]*", text)) if v is not None}
    missing = []
    for label, value in (("invoice number", inv.invoice_number), ("vendor", inv.vendor_name),
                         ("sort code", inv.sort_code), ("account number", inv.account_number)):
        if value and re.sub(r"\s", "", value).upper() not in squashed:
            missing.append(label)
    amounts = [("total", inv.total), ("amount due", inv.amount_due), ("VAT", inv.vat_amount)]
    amounts += [(f"line {i} amount", line.amount) for i, line in enumerate(inv.line_items, 1)]
    for label, value in amounts:
        parsed = money(value)
        if parsed is not None and abs(parsed) not in numbers:
            missing.append(label)
    if missing:
        return [Flag(REVIEW, "not_in_text",
                     "Not found in the document's text, so possibly misread: " + ", ".join(missing) + ".")]
    return []


def _arithmetic(inv):
    flags = []
    total, subtotal = money(inv.total), money(inv.subtotal)
    vat = money(inv.vat_amount) or Decimal(0)
    discount = abs(money(inv.discount) or Decimal(0))
    other = money(inv.other_charges) or Decimal(0)
    amounts = []
    for i, line in enumerate(inv.line_items, 1):
        qty, price, amount = money(line.quantity), money(line.unit_price), money(line.amount)
        amounts.append(amount)
        if None not in (qty, price, amount) and abs(qty * price - amount) > TOLERANCE:
            flags.append(Flag(STOP, "line_maths", f"Line {i}: {qty} x {price} is not {amount}."))
    if not amounts or None in amounts:
        flags.append(Flag(REVIEW, "lines_unchecked", "Line items are missing or incomplete, so they cannot be added up."))
    else:
        expected = subtotal if subtotal is not None else (total - vat + discount - other if total is not None else None)
        if expected is not None and abs(sum(amounts) - expected) > TOLERANCE:
            flags.append(Flag(STOP, "lines_sum", f"Lines add up to {sum(amounts)}, but the document implies {expected}."))
    if total is not None:
        if subtotal is None:
            flags.append(Flag(REVIEW, "no_subtotal", "No subtotal shown, so the total cannot be fully checked."))
        elif abs(subtotal + vat - discount + other - total) > TOLERANCE:
            flags.append(Flag(STOP, "total_maths",
                              f"Subtotal {subtotal} + VAT {vat} - discount {discount} + charges {other} is not total {total}."))
    return flags


def run_checks(inv, text="", history=(), file_hash="", today=None):
    """history: approved invoices as dicts (see register.py). Returns a list of Flags."""
    today = today or date.today()
    flags = []
    add = lambda level, code, message: flags.append(Flag(level, code, message))

    if inv.document_type == "credit_note" or (money(inv.total) or 0) < 0:
        add(STOP, "credit_note", "This is a credit note or negative amount. Do not pay it.")
    elif inv.document_type != "invoice":
        add(STOP, "not_invoice", "This does not look like an invoice.")
    for label, value in (("vendor", inv.vendor_name), ("invoice number", inv.invoice_number)):
        if not (value or "").strip():
            add(STOP, "missing", f"No {label} found.")
    if money(inv.total) is None:
        add(STOP, "missing", "No readable total found.")

    issued, ambiguous = parse_date(inv.invoice_date)
    due, due_ambiguous = parse_date(inv.due_date)
    if not issued:
        add(REVIEW, "date", "Invoice date is missing or unreadable.")
    elif issued > today:
        add(REVIEW, "future_date", f"Invoice date {issued:%d %b %Y} is in the future.")
    if inv.due_date and not due:
        add(REVIEW, "date", "Due date is unreadable.")
    # 03/11 is normal on a UK invoice, so only raise it when there is a reason to doubt day-first.
    foreign = (inv.currency or "").upper() != "GBP"
    implausible = issued is not None and (issued > today or (today - issued).days > 120)
    if (ambiguous and (foreign or implausible)) or (due_ambiguous and foreign):
        add(REVIEW, "ambiguous_date", "A date could be read day-first or month-first. Day-first was assumed.")
    if issued and due and due < issued:
        add(REVIEW, "due_before_issue", "Due date is before the invoice date.")

    if (inv.currency or "").upper() != "GBP":
        add(REVIEW, "currency", f"Currency is {inv.currency or 'not stated'}, not GBP.")
    due_now, total = money(inv.amount_due), money(inv.total)
    if due_now is not None and total is not None and due_now != total:
        add(REVIEW, "amount_due", f"Amount due ({due_now}) differs from total ({total}).")
    if any(PAID.search(w) for w in inv.warnings_on_document) or (due_now == 0 and total):
        add(STOP, "marked_paid", "The document appears to be already paid.")
    if inv.warnings_on_document:
        add(REVIEW, "document_warning", "Seen on the document: " + "; ".join(inv.warnings_on_document))
    if inv.unclear_fields:
        add(REVIEW, "unclear", "Hard to read: " + ", ".join(inv.unclear_fields))
    if total is not None and total >= HIGH_VALUE:
        add(REVIEW, "high_value", f"High value (over {HIGH_VALUE}).")

    flags += _arithmetic(inv)
    flags += _grounding(inv, text)
    flags += _history(inv, history, file_hash)
    return flags


def _history(inv, history, file_hash):
    flags = []
    vendor, number = vendor_key(inv.vendor_name), number_key(inv.invoice_number)
    issued = parse_date(inv.invoice_date)[0]
    same_vendor = [h for h in history if vendor and h["vendor_key"] == vendor]
    if file_hash and any(h["file_hash"] == file_hash for h in history):
        flags.append(Flag(STOP, "duplicate", "This exact file has already been approved."))
    elif number and any(h["number_key"] == number for h in same_vendor):
        flags.append(Flag(STOP, "duplicate", "This supplier and invoice number have already been approved."))
    elif any(money(h["total"]) == money(inv.total) and h["invoice_date"] == str(issued) for h in same_vendor):
        flags.append(Flag(REVIEW, "possible_duplicate",
                          "Same supplier, date and total as an approved invoice with a different number."))
    known = [h["bank"] for h in same_vendor if h["bank"]]
    if bank_key(inv) and known and bank_key(inv) != known[-1]:
        flags.append(Flag(STOP, "bank_changed",
                          "Bank details differ from the last approved invoice. Confirm by phone using a number you already hold."))
    return flags


def verdict(flags):
    levels = {f.level for f in flags}
    return STOP if STOP in levels else REVIEW if REVIEW in levels else OK
