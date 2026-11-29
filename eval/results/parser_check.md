# Parser Comparison (Phase 1 Gate — T14)

Comparison of **PyMuPDF** (`pymupdf`) vs **pdfplumber** (`pdfplumber`) on 5 representative labels (`eval/parser_check.py`).

## Section Headings Detected vs. Label TOC

| Label | TOC Sections | PyMuPDF (bold-filtered) | pdfplumber (plain text) | Notes |
| --- | ---: | ---: | ---: | --- |
| `apixaban` (Eliquis) | 53 | 53 / 53 (0 false pos.) | 53 / 53 (0 false pos.) | Exact match |
| `rivaroxaban` (Xarelto) | 68 | 68 / 68 (0 false pos.) | 74 / 68 (6 false pos.) | pdfplumber plain text misclassifies 6 numbered body lines as headings |
| `metformin` | 25 | 36 (all body sections) | 36 | Label TOC omits 11 body subsections (`2.1`–`2.4`, `5.1`, `5.3`, `6.1`–`6.2`, `14.1`, `16.1`–`16.2`); both parsers find all 36 |
| `simvastatin` (Zocor) | 39 | 39 / 39 (0 false pos.) | 39 / 39 (0 false pos.) | Exact match |
| `insulin_glargine` (Lantus) | 45 | 45 / 45 (0 false pos.) | 46 / 45 (1 false pos.) | pdfplumber plain text misclassifies 1 body line |

## Table Extraction (Dosing & Renal Tables)

| Label | pdfplumber Tables (in body §1–17) | PyMuPDF `find_tables()` | Spot-Check Against PDF |
| --- | ---: | ---: | --- |
| `apixaban` (Eliquis) | 23 | 37 | `apixaban-2.2-002` (§2.2 p.7 pediatric dosing table) preserves all weight bands and Days 1–7 / Days 8+ columns accurately; PyMuPDF over-detects 14 layout/callout boxes |
| `rivaroxaban` (Xarelto) | 40 | 76 | `rivaroxaban-2.1-002` (§2.1 p.7 AF/DVT/PE renal dosing table) preserves `CrCl >50`, `CrCl ≤50`, `CrCl ≥15`, `CrCl <15` rows and food timing accurately; PyMuPDF over-detects 36 boxes |
| `metformin` | 9 | 17 | Section 2 dosing is prose bullets (0 dosing tables); §12/§14 PK and clinical tables extract cleanly with `pdfplumber` |
| `simvastatin` (Zocor) | 13 | 20 | All 13 tables in §1–17 extract cleanly; PyMuPDF over-detects 7 boxes |
| `insulin_glargine` (Lantus) | 19 | 22 | All 19 tables extract cleanly; PyMuPDF over-detects 3 boxes |

## Conclusion

This comparison **confirms the SPEC split: PyMuPDF for text/sections and pdfplumber for tables**. PyMuPDF's `get_text("dict")` exposes bold and font-size metadata per span, which eliminates false-positive section headings in dense labels like `rivaroxaban` (68/68 exact vs. 74/68 in plain-text pdfplumber) and `insulin_glargine` (45/45 exact vs. 46/45). Conversely, `pdfplumber` `find_tables()` produces clean, non-spurious Markdown tables on dosing and renal tables (`apixaban` §2.2 p.7, `rivaroxaban` §2.1 p.7), whereas PyMuPDF's `find_tables()` over-triggers on bordered callout boxes and layout rectangles (up to 76 vs. 40 on `rivaroxaban`).
