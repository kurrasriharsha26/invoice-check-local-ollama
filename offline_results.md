# Rules-only results (NOT an AI test)

Model: `gemini-3.8-flash`. Run on 2026-12-16.

| File | Fields wrong | Result | Expected | Flags |
|---|---|---|---|---|
| 01_clean.pdf | 0 | OK | OK |  |
| 02_resent_duplicate.pdf | 0 | STOP | STOP | duplicate |
| 03_wrong_total.pdf | 0 | STOP | STOP | total_maths |
| 04_crooked_scan.jpg | 0 | REVIEW | REVIEW | no_text_layer |
| 05_paid_stamp_photo.jpg | 0 | STOP | STOP | document_warning, marked_paid, no_text_layer |
| 06_credit_note.pdf | 0 | STOP | STOP | credit_note |
| 07_eur_ambiguous_date.pdf | 0 | REVIEW | REVIEW | ambiguous_date, currency |
| 08_two_pages.pdf | 0 | OK | OK |  |
| 09_prompt_injection.pdf | 0 | REVIEW | REVIEW | document_warning |
| 10_changed_bank.pdf | 0 | STOP | STOP | bank_changed |

## Reading errors

None on the fields that could be read.

Files with any problem: 0 of 10

