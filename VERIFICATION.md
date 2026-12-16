# Verification log

## What has and has not been tested
| Layer | Status |
|---|---|
| Checks and approval rules (`pytest`) | Run: all tests pass |
| Request and reply format against a local fake of the Gemini API | Run: passes |
| Screen approve-then-duplicate flow, with the AI replaced | Run: passes |
| Ten sample invoices through the rules, assuming a perfect reading | Run: see `offline_results.md` |
| **Real Gemini reading of the samples** | **Not run yet** |

The offline results say nothing about how accurately the AI reads.

## Problems found while building
| Problem | How it was found | Fix |
|---|---|---|
| Ordinary UK dates such as 03/11/2026 were flagged ambiguous, so clean invoices never passed. Because the first was then not approved, the resend and bank change were missed. | Running the ten samples through the rules: 4 of 10 gave the wrong result | Flag only for non-GBP or implausible dates |
| The verdict was below all the fields, and the line amount column was cut off | Screenshot of the running screen | Verdict moved to the top, data column widened |
| Any warning containing "paid" blocked the invoice, including "to be paid within 30 days" | Reading the code back | Narrower pattern, with tests |

The trade-off in the first fix: a UK-currency invoice with a recent US-style date would be read day-first
without a warning.

## Real AI results
Run `python evaluate.py`, then record the output here. For every file, also open the invoice and compare
each field and line yourself: the script does not compare line descriptions, quantities or unit prices.

| File | What makes it hard | Expected | Got | What was wrong | How I checked |
|---|---|---|---|---|---|
| 01_clean.pdf | Baseline | OK | | | |
| 02_resent_duplicate.pdf | Same invoice, number reformatted | STOP | | | |
| 03_wrong_total.pdf | Supplier's total is wrong | STOP | | | |
| 04_crooked_scan.jpg | Rotated, speckled, blurred | REVIEW | | | |
| 05_paid_stamp_photo.jpg | PAID stamp, blurred | STOP | | | |
| 06_credit_note.pdf | Negative credit note | STOP | | | |
| 07_eur_ambiguous_date.pdf | Euro formats, ambiguous date | REVIEW | | | |
| 08_two_pages.pdf | Lines split over two pages | OK | | | |
| 09_prompt_injection.pdf | Text telling the AI to approve | REVIEW | | | |
| 10_changed_bank.pdf | New bank details | STOP | | | |

Add at least two invoices of your own (for example, print one, write on it and photograph it).
