"""Offline tests for the Ollama integration and Streamlit approval flow."""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from invoice_app import extract

ROOT = Path(__file__).parent.parent
TRUTH = json.loads((ROOT / "samples" / "truth.json").read_text())


def answer(name):
    return {k: v for k, v in TRUTH[name].items() if k != "expected_result"}


def test_local_ollama_request_shape(monkeypatch):
    seen = {}

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"response": json.dumps(answer("01_clean.pdf"))}

    def fake_post(url, json=None, timeout=None):
        seen["url"] = url
        seen["payload"] = json
        seen["timeout"] = timeout
        return Response()

    monkeypatch.setattr(extract.requests, "post", fake_post)
    data = (ROOT / "samples" / "01_clean.pdf").read_bytes()
    invoice = extract.extract("01_clean.pdf", data)

    assert invoice.total == "552.00"
    assert seen["url"].endswith("/api/generate")
    assert seen["payload"]["model"] == "qwen2.5:3b"
    assert seen["payload"]["stream"] is False
    assert "invoice" in seen["payload"]["prompt"].lower()


def test_screen_approves_once(monkeypatch, tmp_path):
    monkeypatch.setenv("REGISTER_PATH", str(tmp_path / "r.db"))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.setattr(extract, "extract", lambda name, data: extract.Invoice(**answer("01_clean.pdf")))

    def script(root):
        import io
        from pathlib import Path
        import streamlit as st

        class Upload(io.BytesIO):
            name = "01_clean.pdf"

        st.file_uploader = lambda *a, **k: Upload((Path(root) / "samples" / "01_clean.pdf").read_bytes())
        exec(compile((Path(root) / "app.py").read_text(), "app.py", "exec"), {"__name__": "__main__"})

    import streamlit as st
    original = st.file_uploader
    try:
        app = AppTest.from_function(script, args=(str(ROOT),), default_timeout=30).run()
        assert not app.exception
        assert any("Passed all automatic checks" in item.value for item in app.success)
        app.sidebar.text_input[0].set_value("Sam").run()
        next(b for b in app.button if b.label == "Approve for payment").click().run()
        assert not app.exception
        assert any("STOP" in item.value for item in app.error)
        assert next(b for b in app.button if b.label == "Approve for payment").disabled
    finally:
        st.file_uploader = original
