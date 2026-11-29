"""Section and table parser for FDA Prescribing Information (PLR) PDFs."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
import pymupdf

_TOC_HEADER_RE = re.compile(r"FULL PRESCRIBING INFORMATION:\s*CONTENTS\*?", re.I)
_FPI_HEADER_RE = re.compile(r"^\*?\s*FULL PRESCRIBING INFORMATION\s*$", re.I)
_HIGHLIGHTS_RE = re.compile(r"HIGHLIGHTS OF PRESCRIBING INFORMATION", re.I)
_BOXED_WARNING_RE = re.compile(r"^(?:BOXED WARNING|WARNING:\s*.+)$")
_TOP_SECTION_RE = re.compile(r"^(\d{1,2})\.?\s+([A-Z][A-Z0-9\s,&/\-\(\)\.\':]+)$")
_SUB_SECTION_RE = re.compile(r"^(\d{1,2}\.\d{1,2})\s+([A-Za-z].+)$")
_TOC_ENTRY_RE = re.compile(r"^(BOXED WARNING|\d{1,2}(?:\.\d{1,2})?)\s+\S+")
_POST_17_STOP_RE = re.compile(
    r"^(?:MEDICATION GUIDE|PATIENT INFORMATION|INSTRUCTIONS FOR USE|"
    r"PATIENT PACKAGE INSERT|PACKAGE LABEL\.PRINCIPAL DISPLAY PANEL|"
    r"PRINCIPAL DISPLAY PANEL)\s*$",
    re.I,
)
_NOISE_LINE_RE = re.compile(
    r"^(?:Reference ID:\s*\d+|Page \d+ of \d+|This label may not be the latest approved)",
    re.I,
)


@dataclass
class PageText:
    """Text belonging to a single 1-indexed PDF page."""

    page: int
    text: str


@dataclass
class TableBlock:
    """A Markdown-serialized table extracted from a single PDF page."""

    page: int
    y0: float
    markdown: str


@dataclass
class Section:
    """A parsed section or subsection of an FDA label."""

    section_number: str
    section_title: str
    page_start: int
    page_end: int
    text: str
    pages: list[PageText] = field(default_factory=list)
    tables: list[TableBlock] = field(default_factory=list)


@dataclass
class ParsedLabel:
    """Parsed structure of a single drug label PDF."""

    drug_id: str
    sections: list[Section]
    toc_sections: list[str]
    total_pages: int


@dataclass
class _Line:
    page: int
    text: str
    is_bold: bool
    font_size: float
    bbox: tuple[float, float, float, float]


def _rows_to_markdown(rows: list[list[str | None]]) -> str:
    """Serialize pdfplumber table rows to a clean Markdown table."""
    cleaned: list[list[str]] = []
    for row in rows:
        cells = [" ".join((c or "").split()).replace("|", "\\|") for c in row]
        if any(cells):
            cleaned.append(cells)
    if len(cleaned) < 2:
        return ""
    col_count = max(len(r) for r in cleaned)
    if col_count < 2:
        return ""
    padded = [r + [""] * (col_count - len(r)) for r in cleaned]
    header = "| " + " | ".join(padded[0]) + " |"
    sep = "| " + " | ".join(["---"] * col_count) + " |"
    body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
    return "\n".join([header, sep, *body])


def _extract_tables_by_page(
    pdf_path: Path,
) -> dict[int, list[tuple[tuple[float, float, float, float], str]]]:
    """Extract multi-column tables from each page using pdfplumber."""
    by_page: dict[int, list[tuple[tuple[float, float, float, float], str]]] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for idx, page in enumerate(pdf.pages):
            page_num = idx + 1
            for tbl in page.find_tables():
                rows = tbl.extract()
                md = _rows_to_markdown(rows)
                if md:
                    bbox = tuple(float(v) for v in tbl.bbox)
                    by_page.setdefault(page_num, []).append((bbox, md))  # type: ignore[arg-type]
    return by_page


def _inside_any_bbox(
    line_bbox: tuple[float, float, float, float],
    table_bboxes: list[tuple[float, float, float, float]],
    tol: float = 2.0,
) -> bool:
    """Return True if the center of line_bbox falls inside any table bbox."""
    cx = (line_bbox[0] + line_bbox[2]) / 2.0
    cy = (line_bbox[1] + line_bbox[3]) / 2.0
    for x0, y0, x1, y1 in table_bboxes:
        if (x0 - tol) <= cx <= (x1 + tol) and (y0 - tol) <= cy <= (y1 + tol):
            return True
    return False


def _extract_lines(pdf_path: Path) -> tuple[list[_Line], int]:
    """Extract ordered lines with bold/font-size/bbox metadata from a PDF."""
    doc = pymupdf.open(pdf_path)
    try:
        total_pages = len(doc)
        lines: list[_Line] = []
        for page_idx in range(total_pages):
            page_num = page_idx + 1
            page_dict = doc[page_idx].get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue
                    text = "".join(s.get("text", "") for s in spans).strip()
                    if not text or _NOISE_LINE_RE.match(text):
                        continue
                    max_size = max(float(s.get("size", 0.0)) for s in spans)
                    is_bold = any(
                        bool(s.get("flags", 0) & 16) or "bold" in str(s.get("font", "")).lower()
                        for s in spans
                        if s.get("text", "").strip()
                    )
                    raw_bbox = line.get("bbox", (0.0, 0.0, 0.0, 0.0))
                    bbox = (
                        float(raw_bbox[0]),
                        float(raw_bbox[1]),
                        float(raw_bbox[2]),
                        float(raw_bbox[3]),
                    )
                    lines.append(
                        _Line(
                            page=page_num,
                            text=text,
                            is_bold=is_bold,
                            font_size=max_size,
                            bbox=bbox,
                        )
                    )
        return lines, total_pages
    finally:
        doc.close()


def _build_section(
    section_number: str,
    section_title: str,
    line_items: list[_Line],
    table_bboxes_by_page: dict[int, list[tuple[float, float, float, float]]] | None = None,
) -> Section:
    """Assemble a Section from its constituent lines, excluding table-region prose."""
    by_page: dict[int, list[str]] = {}
    all_pages: set[int] = set()
    for item in line_items:
        all_pages.add(item.page)
        if (
            table_bboxes_by_page
            and section_number not in {"H", "BOXED WARNING"}
            and _inside_any_bbox(item.bbox, table_bboxes_by_page.get(item.page, []))
        ):
            continue
        by_page.setdefault(item.page, []).append(item.text)
    pages = [
        PageText(page=p, text="\n".join(txt_lines)) for p, txt_lines in sorted(by_page.items())
    ]
    page_start = min(all_pages) if all_pages else 1
    page_end = max(all_pages) if all_pages else 1
    full_text = "\n".join(pt.text for pt in pages)
    return Section(
        section_number=section_number,
        section_title=section_title,
        page_start=page_start,
        page_end=page_end,
        text=full_text,
        pages=pages,
    )


def parse_label(
    pdf_path: Path,
    drug_id: str = "",
    *,
    extract_tables: bool = False,
) -> ParsedLabel:
    """Parse an FDA Prescribing Information PDF into sections with page ranges."""
    lines, total_pages = _extract_lines(pdf_path)
    if not drug_id:
        drug_id = pdf_path.stem

    tables_by_page = _extract_tables_by_page(pdf_path) if extract_tables else {}
    table_bboxes_by_page = {p: [bbox for bbox, _ in items] for p, items in tables_by_page.items()}

    toc_idx: int | None = None
    fpi_idx: int | None = None
    hl_idx: int | None = None

    for idx, ln in enumerate(lines):
        if hl_idx is None and _HIGHLIGHTS_RE.search(ln.text):
            hl_idx = idx
        if toc_idx is None and _TOC_HEADER_RE.search(ln.text):
            toc_idx = idx
        if fpi_idx is None and _FPI_HEADER_RE.match(ln.text) and (toc_idx is None or idx > toc_idx):
            fpi_idx = idx
            break

    sections: list[Section] = []
    toc_sections: list[str] = []

    if hl_idx is not None:
        hl_end = toc_idx if toc_idx is not None else (fpi_idx if fpi_idx is not None else hl_idx)
        if hl_end > hl_idx:
            sections.append(
                _build_section(
                    "H",
                    "HIGHLIGHTS OF PRESCRIBING INFORMATION",
                    lines[hl_idx:hl_end],
                )
            )

    if toc_idx is not None and fpi_idx is not None and fpi_idx > toc_idx:
        for ln in lines[toc_idx + 1 : fpi_idx]:
            m = _TOC_ENTRY_RE.match(ln.text)
            if m:
                key = m.group(1)
                if key not in toc_sections:
                    toc_sections.append(key)

    body_start = fpi_idx + 1 if fpi_idx is not None else 0
    current_num: str | None = None
    current_title: str = ""
    current_lines: list[_Line] = []
    current_top: int = 0
    seen_top_sections: set[int] = set()
    body_section_anchors: list[tuple[int, float, int]] = []  # (page, y0, section_idx)

    def _flush() -> None:
        if current_num is not None and current_lines:
            sections.append(
                _build_section(
                    current_num,
                    current_title,
                    current_lines,
                    table_bboxes_by_page=table_bboxes_by_page,
                )
            )

    for ln in lines[body_start:]:
        if current_top >= 14 and _POST_17_STOP_RE.match(ln.text):
            break

        if (
            current_top == 0
            and _BOXED_WARNING_RE.match(ln.text)
            and (ln.is_bold or ln.text.startswith("WARNING:") or ln.text == "BOXED WARNING")
        ):
            if current_num != "BOXED WARNING":
                _flush()
                current_num = "BOXED WARNING"
                current_title = ln.text if ln.text.startswith("WARNING:") else "BOXED WARNING"
                current_lines = [ln]
                continue

        top_m = _TOP_SECTION_RE.match(ln.text)
        if top_m and ln.is_bold:
            sec_num = int(top_m.group(1))
            if 1 <= sec_num <= 17 and sec_num >= current_top and sec_num not in seen_top_sections:
                _flush()
                current_top = sec_num
                seen_top_sections.add(sec_num)
                current_num = str(sec_num)
                current_title = top_m.group(2).strip()
                current_lines = [ln]
                body_section_anchors.append((ln.page, ln.bbox[1], len(sections)))
                continue

        sub_m = _SUB_SECTION_RE.match(ln.text)
        if sub_m and ln.is_bold and current_top > 0:
            sub_id = sub_m.group(1)
            sub_major = int(sub_id.split(".")[0])
            if sub_major == current_top:
                _flush()
                current_num = sub_id
                current_title = sub_m.group(2).strip()
                current_lines = [ln]
                body_section_anchors.append((ln.page, ln.bbox[1], len(sections)))
                continue

        if current_num is not None:
            current_lines.append(ln)

    _flush()

    if extract_tables and body_section_anchors:
        for page_num, tbl_items in sorted(tables_by_page.items()):
            for bbox, md in tbl_items:
                tbl_y0 = bbox[1]
                target_idx: int | None = None
                for anc_page, anc_y0, sec_idx in body_section_anchors:
                    if anc_page < page_num or (anc_page == page_num and anc_y0 <= tbl_y0):
                        target_idx = sec_idx
                    else:
                        break
                if target_idx is not None:
                    sec = sections[target_idx]
                    if page_num <= sec.page_end:
                        sec.tables.append(TableBlock(page=page_num, y0=tbl_y0, markdown=md))

    return ParsedLabel(
        drug_id=drug_id,
        sections=sections,
        toc_sections=toc_sections,
        total_pages=total_pages,
    )


def report(
    csv_path: Path = Path("data/drugs.csv"),
    raw_dir: Path = Path("data/raw"),
) -> list[dict[str, object]]:
    """Compare detected body sections against each label's TOC across all drugs."""
    with csv_path.open(newline="", encoding="utf-8") as f:
        drug_ids = [row["drug_id"].strip() for row in csv.DictReader(f)]

    results: list[dict[str, object]] = []
    for drug_id in drug_ids:
        pdf_path = raw_dir / f"{drug_id}.pdf"
        if not pdf_path.exists():
            continue
        parsed = parse_label(pdf_path, drug_id=drug_id)
        detected = {
            s.section_number
            for s in parsed.sections
            if s.section_number not in {"H", "BOXED WARNING"}
        }
        toc_set = {t for t in parsed.toc_sections if t != "BOXED WARNING"}
        missing = sorted(toc_set - detected, key=lambda x: [int(p) for p in x.split(".")])
        extra = sorted(detected - toc_set, key=lambda x: [int(p) for p in x.split(".")])
        results.append(
            {
                "drug_id": drug_id,
                "toc_count": len(toc_set),
                "detected_count": len(detected),
                "missing_from_body": missing,
                "extra_in_body": extra,
                "boxed_warning": any(s.section_number == "BOXED WARNING" for s in parsed.sections),
            }
        )
    return results
