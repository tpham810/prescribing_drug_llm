"""Compare PyMuPDF and pdfplumber on section headings and dosing/renal tables."""

from __future__ import annotations

import re
from pathlib import Path

import pdfplumber
import pymupdf

from prescribing_drug_llm.parse import parse_label

LABELS = [
    "apixaban",
    "rivaroxaban",
    "metformin",
    "simvastatin",
    "insulin_glargine",
]

_TOP_RE = re.compile(r"^(\d{1,2})\.?\s+([A-Z][A-Z0-9\s,&/\-\(\)\.\':]+)$")
_SUB_RE = re.compile(r"^(\d{1,2}\.\d{1,2})\s+([A-Za-z].+)$")


def _pdfplumber_heading_count(pdf_path: Path) -> int:
    """Count numbered section/subsection headings from plain pdfplumber text."""
    found: set[str] = set()
    in_body = False
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.splitlines():
                s = line.strip()
                if re.match(r"^\*?\s*FULL PRESCRIBING INFORMATION\s*$", s, re.I):
                    in_body = True
                    continue
                if not in_body:
                    continue
                if re.match(
                    r"^(?:MEDICATION GUIDE|PATIENT INFORMATION|INSTRUCTIONS FOR USE)$", s, re.I
                ):
                    return len(found)
                m_top = _TOP_RE.match(s)
                if m_top and 1 <= int(m_top.group(1)) <= 17:
                    found.add(m_top.group(1))
                    continue
                m_sub = _SUB_RE.match(s)
                if m_sub and 1 <= int(m_sub.group(1).split(".")[0]) <= 17:
                    found.add(m_sub.group(1))
    return len(found)


def _pymupdf_table_count(pdf_path: Path) -> int:
    """Count tables detected by PyMuPDF find_tables() across the label."""
    doc = pymupdf.open(pdf_path)
    total = 0
    for page in doc:
        tabs = page.find_tables()
        for t in tabs.tables:
            data = t.extract()
            if len(data) >= 2 and max((len(r) for r in data), default=0) >= 2:
                total += 1
    doc.close()
    return total


def main() -> int:
    """Print comparison metrics for the 5 Phase-1 gate labels."""
    raw_dir = Path("data/raw")
    for drug_id in LABELS:
        pdf_path = raw_dir / f"{drug_id}.pdf"
        parsed = parse_label(pdf_path, drug_id=drug_id, extract_tables=True)
        pymupdf_secs = len(
            [s for s in parsed.sections if s.section_number not in {"H", "BOXED WARNING"}]
        )
        toc_count = len([t for t in parsed.toc_sections if t != "BOXED WARNING"])
        plumber_secs = _pdfplumber_heading_count(pdf_path)
        plumber_tables = sum(len(s.tables) for s in parsed.sections)
        pymupdf_tables = _pymupdf_table_count(pdf_path)

        dosing_tables = [
            (s.section_number, t.page, t.markdown.splitlines()[0] if t.markdown else "")
            for s in parsed.sections
            if s.section_number.startswith("2")
            for t in s.tables
        ]
        print(
            f"{drug_id:18s} | TOC={toc_count:2d} | PyMuPDF_sec={pymupdf_secs:2d} | "
            f"pdfplumber_sec={plumber_secs:2d} | pdfplumber_tbl={plumber_tables:2d} | "
            f"PyMuPDF_tbl={pymupdf_tables:2d}"
        )
        for sec, pg, hdr in dosing_tables[:3]:
            print(f"    dosing table §{sec} p.{pg}: {hdr[:90]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
