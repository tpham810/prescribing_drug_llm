"""Unit tests for the FDA label section parser."""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from prescribing_drug_llm.parse import parse_label

FIXTURE_PDF = Path("tests/fixtures/apixaban.pdf")
FIXTURE_SECTIONS = Path("tests/fixtures/apixaban_sections.json")


def test_apixaban_sections_match_fixture() -> None:
    """Apixaban fixture parses to the expected section numbers, titles, and page ranges."""
    expected = json.loads(FIXTURE_SECTIONS.read_text(encoding="utf-8"))
    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban")
    actual = [
        {
            "section_number": s.section_number,
            "section_title": s.section_title,
            "page_start": s.page_start,
            "page_end": s.page_end,
        }
        for s in parsed.sections
    ]
    assert actual == expected


def test_highlights_and_toc_not_body_sections() -> None:
    """Highlights and TOC are separated from body sections and post-17 appendices are excluded."""
    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban")
    by_num = {s.section_number: s for s in parsed.sections}

    assert "H" in by_num
    assert by_num["H"].page_start == 1
    assert "BOXED WARNING" in by_num
    assert by_num["BOXED WARNING"].page_start > by_num["H"].page_end
    assert by_num["1"].page_start >= by_num["BOXED WARNING"].page_end
    assert by_num["17"].page_end < parsed.total_pages
    assert "What is the most important information" not in by_num["17"].text


def test_toc_coverage_matches_detected_sections() -> None:
    """Detected body sections cover every entry in apixaban's TOC."""
    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban")
    detected = {
        s.section_number for s in parsed.sections if s.section_number not in {"H", "BOXED WARNING"}
    }
    toc_set = {t for t in parsed.toc_sections if t != "BOXED WARNING"}
    assert toc_set - detected == set()


def test_extract_lines_closes_pdf_on_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """PyMuPDF document handle is closed even if reading fails."""

    class _FakeDoc:
        def __init__(self) -> None:
            self.closed = False

        def __len__(self) -> int:
            raise RuntimeError("corrupt")

        def close(self) -> None:
            self.closed = True

    fake_doc = _FakeDoc()
    monkeypatch.setattr(pymupdf, "open", lambda path: fake_doc)

    with pytest.raises(RuntimeError, match="corrupt"):
        parse_label(tmp_path / "bad.pdf")

    assert fake_doc.closed is True
