"""A small SQLite list of approved invoices: the memory used to catch double payment."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from .checks import STOP, bank_key, money, number_key, parse_date, run_checks, vendor_key, verdict


def connect(path="register.db"):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)  # we manage transactions
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS approved (
        id INTEGER PRIMARY KEY, approved_at TEXT, approved_by TEXT, file_hash TEXT,
        vendor_key TEXT, number_key TEXT, vendor TEXT, invoice_number TEXT, invoice_date TEXT,
        total TEXT, bank TEXT, flags TEXT, reason TEXT, ai_reading TEXT, approved_reading TEXT,
        UNIQUE (vendor_key, number_key))""")
    return db


def history(db):
    return [dict(row) for row in db.execute("SELECT * FROM approved ORDER BY id")]


def approve(db, inv, ai_reading, text, file_hash, user, reason="", checked=False, today=None):
    """Re-runs every check inside a write lock, so two clerks cannot both approve one invoice."""
    if not user.strip():
        raise ValueError("Enter your name before approving.")
    with closing(db.cursor()) as cur:
        cur.execute("BEGIN IMMEDIATE")
        try:
            flags = run_checks(inv, text, history(db), file_hash, today)
            codes = {f.code for f in flags}
            if "duplicate" in codes:
                raise ValueError("Already approved. It cannot be approved again.")
            if "missing" in codes:
                raise ValueError("Supplier, invoice number and total are all required.")
            if verdict(flags) == STOP and not reason.strip():
                raise ValueError("A written reason is required to override a STOP.")
            if verdict(flags) != "OK" and not checked:
                raise ValueError("Confirm that you compared the values with the document.")
            cur.execute(
                "INSERT INTO approved VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"), user.strip(), file_hash,
                 vendor_key(inv.vendor_name), number_key(inv.invoice_number), inv.vendor_name,
                 inv.invoice_number, str(parse_date(inv.invoice_date)[0]), str(money(inv.total)),
                 bank_key(inv), json.dumps([f.code for f in flags]), reason.strip(),
                 ai_reading.model_dump_json(), inv.model_dump_json()))
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise
