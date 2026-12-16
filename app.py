"""Streamlit screen: upload, compare with the document, fix, approve."""
import csv
import hashlib
import io
import os

import pypdfium2 as pdfium
import streamlit as st

from invoice_app import checks, extract, register

st.set_page_config(page_title="Invoice check", layout="wide")


def setting(name):
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except (FileNotFoundError, KeyError):
        pass
    return os.environ.get(name, "")


def page_images(data):
    if not data.startswith(b"%PDF"):
        return [data]
    return [page.render(scale=1.5).to_pil() for page in pdfium.PdfDocument(data)]


password = setting("APP_PASSWORD")
if password and st.sidebar.text_input("Demo password", type="password") != password:
    st.info("Enter the demo password in the sidebar.")
    st.stop()

st.title("Invoice check")
st.info("Local AI mode: invoices are processed on this computer using Ollama. No Gemini API key is used.")
db = register.connect(setting("REGISTER_PATH") or "register.db")
user = st.sidebar.text_input("Your name (recorded on approval)")

upload = st.file_uploader("Upload one invoice (PDF, PNG or JPEG)", type=["pdf", "png", "jpg", "jpeg"])
if upload:
    data = upload.getvalue()
    file_hash = hashlib.sha256(data).hexdigest()
    cache = st.session_state.setdefault("readings", {})
    if file_hash not in cache:
        try:
            with st.spinner("Reading invoice with local AI... Please wait."):
                cache[file_hash] = extract.extract(upload.name, data)
        except ValueError as exc:
            st.error(f"Could not use this file: {exc}")
            st.stop()
        except Exception as exc:
            st.error(f"Local AI could not read this invoice. Nothing can be approved. {type(exc).__name__}: {exc}")
            st.info("Check that Ollama is running and qwen2.5:3b is installed. Scanned files also require Tesseract OCR.")
            st.stop()

    original = cache[file_hash]
    text = extract.pdf_text(data)

    summary = st.container()
    left, right = st.columns([2, 3])
    with left:
        st.subheader("Document")
        for image in page_images(data):
            st.image(image, width="stretch")

    with right:
        st.subheader("What was read (correct anything wrong)")
        edited = {}
        fields = [
            ("vendor_name", "Supplier"), ("invoice_number", "Invoice number"),
            ("invoice_date", "Invoice date"), ("due_date", "Due date"),
            ("po_number", "PO number"), ("currency", "Currency"),
            ("subtotal", "Subtotal"), ("vat_amount", "VAT"),
            ("discount", "Discount"), ("other_charges", "Other charges"),
            ("total", "Total"), ("amount_due", "Amount due"),
            ("sort_code", "Sort code"), ("account_number", "Account / IBAN"),
        ]
        columns = st.columns(2)
        for i, (name, label) in enumerate(fields):
            value = columns[i % 2].text_input(label, getattr(original, name) or "", key=f"{file_hash}{name}")
            edited[name] = value.strip() or None

        keys = list(extract.LineItem.model_fields)
        rows = [line.model_dump() for line in original.line_items] or [dict.fromkeys(keys)]
        table = st.data_editor(
            rows, num_rows="dynamic", width="stretch", key=f"{file_hash}lines",
            column_config={k: st.column_config.TextColumn(k.replace("_", " ").title()) for k in keys},
        )
        edited["line_items"] = [extract.LineItem(**row) for row in table if any(row.values())]
        invoice = original.model_copy(update=edited)

        flags = checks.run_checks(invoice, text, register.history(db), file_hash)
        result = checks.verdict(flags)
        with summary:
            if result == checks.STOP:
                st.error("STOP: do not approve until the problems below are resolved.")
            elif result == checks.REVIEW:
                st.warning("NEEDS A LOOK: compare the points below with the document.")
            else:
                st.success("Passed all automatic checks. You are still the approver.")
            for flag in sorted(flags, key=lambda f: f.level != checks.STOP):
                st.markdown(f"- **{'STOP' if flag.level == checks.STOP else 'Check'}:** {flag.message}")

        if invoice != original:
            st.caption("You have edited the local AI reading. Both versions are kept on approval.")

        checked = st.checkbox("I compared these values with the document", key=f"{file_hash}checked") if result != checks.OK else False
        reason = st.text_input("Reason for overriding STOP", key=f"{file_hash}reason") if result == checks.STOP else ""
        blocked = any(f.code in ("duplicate", "missing") for f in flags)
        if st.button("Approve for payment", type="primary", disabled=blocked):
            try:
                register.approve(db, invoice, original, text, file_hash, user, reason, checked)
                st.session_state["message"] = f"Approved {invoice.invoice_number}."
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

if "message" in st.session_state:
    st.toast(st.session_state.pop("message"))

st.divider()
st.subheader("Approved invoices")
approved = register.history(db)
if approved:
    shown = ["approved_at", "approved_by", "vendor", "invoice_number", "invoice_date", "total", "reason"]
    st.dataframe([{k: row[k] for k in shown} for row in approved], width="stretch")
    out = io.StringIO()
    writer = csv.DictWriter(out, shown, extrasaction="ignore")
    writer.writeheader()
    for row in approved:
        writer.writerow({k: "'" + str(v) if str(v).startswith(("=", "+", "-", "@")) else v for k, v in row.items()})
    st.download_button("Download as CSV", out.getvalue(), "approved.csv", "text/csv")
    if st.button("Reset demo register"):
        db.execute("DELETE FROM approved")
        st.rerun()
else:
    st.caption("Nothing approved yet.")
