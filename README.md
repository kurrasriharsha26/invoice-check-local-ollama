# Local Invoice Check (Ollama)

A local-first invoice review demo. It uses Streamlit for the interface, Ollama (`qwen2.5:3b` by default) for structured invoice extraction, Python checks for validation, and SQLite for the approval register. No Gemini API key is required.

## Requirements
- Windows 10/11
- Python 3.11+
- Ollama for Windows: https://ollama.com/download/windows
- Optional for scanned PDFs/images: Tesseract OCR for Windows: https://github.com/UB-Mannheim/tesseract/wiki

## Setup (CMD)
Open CMD in the `invoice-check` project directory:

```cmd
py -3.11 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
ollama pull qwen2.5:3b
```

Keep Ollama running (the Windows Ollama app normally starts its local service). Then start the UI:

```cmd
streamlit run app.py
```

Open the local URL printed by Streamlit, usually http://localhost:8501.
Check here :
Demo Video: https://drive.google.com/file/d/1DMBfBXSdrmrvNZ3fmdBDSdLNAxjyW2jV/view?usp=sharing

## Notes
- Text-based PDFs can be read without Tesseract.
- Scanned PDFs and image invoices need Tesseract installed and available on PATH.
- Ollama runs on the same computer at `http://127.0.0.1:11434` by default. Configure `OLLAMA_URL` or `OLLAMA_MODEL` as environment variables if needed.
- Invoice extraction can be wrong. Always compare every field against the original document. The software is a review aid, not an autonomous payment system.
- The SQLite register stores approvals locally in `register.db`. Use only synthetic/demo invoices while testing.
- Do not upload confidential or real financial documents to an unreviewed demo deployment.

## Tests
Install dev dependencies and run:

```cmd
python -m pip install -r requirements-dev.txt
python -m pytest -q
```
