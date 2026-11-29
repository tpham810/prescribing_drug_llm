"""Unit tests for table extraction and section-aware chunking."""

from __future__ import annotations

from pathlib import Path

from prescribing_drug_llm.chunk import chunk_label, chunk_section
from prescribing_drug_llm.parse import PageText, Section, TableBlock, parse_label

FIXTURE_PDF = Path("tests/fixtures/apixaban.pdf")


def test_chunks_never_cross_section_boundaries() -> None:
    """Each chunk carries a single section_number and valid metadata."""
    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=True)
    chunks = chunk_label(parsed, label_revision_date="2026-11")

    assert len(chunks) > 50
    for c in chunks:
        assert c.drug_id == "apixaban"
        assert c.section_number
        assert c.section_title
        assert 1 <= c.page_start <= c.page_end <= parsed.total_pages
        assert c.label_revision_date == "2026-11"
        assert c.text.strip()


def test_table_chunks_are_intact_and_marked() -> None:
    """Table chunks have is_table=True and are never split even if large."""
    big_rows = "\n".join(f"| Row {i} | {'word ' * 20}|" for i in range(40))
    big_table = f"| Col A | Col B |\n| --- | --- |\n{big_rows}"
    sec = Section(
        section_number="2.1",
        section_title="Recommended Dose",
        page_start=3,
        page_end=3,
        text="Intro prose.",
        pages=[PageText(page=3, text="Intro prose.")],
        tables=[TableBlock(page=3, y0=100.0, markdown=big_table)],
    )
    chunks = chunk_section("apixaban", sec, label_revision_date="2026-11")

    prose = [c for c in chunks if not c.is_table]
    tables = [c for c in chunks if c.is_table]
    assert len(prose) == 1
    assert len(tables) == 1
    assert tables[0].text == big_table
    assert tables[0].page_start == 3
    assert tables[0].page_end == 3


def test_table_text_not_duplicated_in_prose() -> None:
    """Extracted table text is excluded from the surrounding prose chunks."""
    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=True)
    chunks = chunk_label(parsed, label_revision_date="2026-11")

    table_chunks = [c for c in chunks if c.is_table]
    assert len(table_chunks) >= 1

    # Pick a table chunk with distinctive multi-word cell text
    prose_by_sec: dict[str, str] = {}
    for c in chunks:
        if not c.is_table:
            prose_by_sec[c.section_number] = prose_by_sec.get(c.section_number, "") + " " + c.text

    for tc in table_chunks[:5]:
        lines = [ln for ln in tc.text.splitlines() if not ln.startswith("| ---")]
        if len(lines) >= 2:
            # First data row cell text should not appear verbatim as a whole row in prose
            cells = [
                cell.strip() for cell in lines[1].strip("|").split("|") if len(cell.strip()) > 12
            ]
            if cells:
                sec_prose = prose_by_sec.get(tc.section_number, "")
                assert cells[0] not in sec_prose or tc.section_number not in prose_by_sec
