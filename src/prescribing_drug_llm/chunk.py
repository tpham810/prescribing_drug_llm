"""Section-aware and table-preserving chunker for parsed FDA labels."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from pydantic import BaseModel

from prescribing_drug_llm.parse import ParsedLabel, Section, parse_label

DEFAULT_CSV = Path("data/drugs.csv")
DEFAULT_RAW_DIR = Path("data/raw")
DEFAULT_CHUNKS_PATH = Path("data/processed/chunks.jsonl")


class Chunk(BaseModel):
    """A single indexed chunk of an FDA prescribing label."""

    chunk_id: str
    drug_id: str
    section_number: str
    section_title: str
    page_start: int
    page_end: int
    is_table: bool
    label_revision_date: str
    text: str


def _split_prose_with_pages(
    section: Section,
    max_words: int = 300,
    overlap_words: int = 45,
) -> list[tuple[str, int, int]]:
    """Split section prose into overlapping word windows with exact page ranges."""
    tokens: list[tuple[str, int]] = []
    for pt in section.pages:
        for word in pt.text.split():
            tokens.append((word, pt.page))

    if not tokens:
        return []

    step = max(1, max_words - overlap_words)
    windows: list[tuple[str, int, int]] = []
    start = 0
    while start < len(tokens):
        end = min(len(tokens), start + max_words)
        slice_tokens = tokens[start:end]
        chunk_text = " ".join(w for w, _ in slice_tokens)
        p_start = slice_tokens[0][1]
        p_end = slice_tokens[-1][1]
        windows.append((chunk_text, p_start, p_end))
        if end >= len(tokens):
            break
        start += step
    return windows


def chunk_section(
    drug_id: str,
    section: Section,
    label_revision_date: str,
    max_words: int = 300,
    overlap_words: int = 45,
) -> list[Chunk]:
    """Convert a parsed Section into prose chunks and intact table chunks."""
    chunks: list[Chunk] = []
    sec_slug = section.section_number.replace(" ", "_")
    idx = 1

    for text, p_start, p_end in _split_prose_with_pages(
        section, max_words=max_words, overlap_words=overlap_words
    ):
        chunks.append(
            Chunk(
                chunk_id=f"{drug_id}-{sec_slug}-{idx:03d}",
                drug_id=drug_id,
                section_number=section.section_number,
                section_title=section.section_title,
                page_start=p_start,
                page_end=p_end,
                is_table=False,
                label_revision_date=label_revision_date,
                text=text,
            )
        )
        idx += 1

    for tbl in section.tables:
        chunks.append(
            Chunk(
                chunk_id=f"{drug_id}-{sec_slug}-{idx:03d}",
                drug_id=drug_id,
                section_number=section.section_number,
                section_title=section.section_title,
                page_start=tbl.page,
                page_end=tbl.page,
                is_table=True,
                label_revision_date=label_revision_date,
                text=tbl.markdown,
            )
        )
        idx += 1

    return chunks


def chunk_label(
    parsed: ParsedLabel,
    label_revision_date: str,
    max_words: int = 300,
    overlap_words: int = 45,
) -> list[Chunk]:
    """Chunk all sections of a ParsedLabel without crossing section boundaries."""
    all_chunks: list[Chunk] = []
    for section in parsed.sections:
        all_chunks.extend(
            chunk_section(
                drug_id=parsed.drug_id,
                section=section,
                label_revision_date=label_revision_date,
                max_words=max_words,
                overlap_words=overlap_words,
            )
        )
    return all_chunks


def build_all_chunks(
    csv_path: Path = DEFAULT_CSV,
    raw_dir: Path = DEFAULT_RAW_DIR,
    out_path: Path = DEFAULT_CHUNKS_PATH,
) -> list[Chunk]:
    """Parse and chunk all labels in drugs.csv, writing chunks.jsonl."""
    with csv_path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    all_chunks: list[Chunk] = []
    for row in rows:
        drug_id = row["drug_id"].strip()
        rev_date = row["label_revision_date"].strip()
        pdf_path = raw_dir / f"{drug_id}.pdf"
        if not pdf_path.exists():
            continue
        parsed = parse_label(pdf_path, drug_id=drug_id, extract_tables=True)
        all_chunks.extend(chunk_label(parsed, label_revision_date=rev_date))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for chunk in all_chunks:
            f.write(json.dumps(chunk.model_dump(), ensure_ascii=False) + "\n")

    return all_chunks


def main() -> int:
    """CLI entry point to build data/processed/chunks.jsonl."""
    chunks = build_all_chunks()
    print(f"Wrote {len(chunks)} chunks to {DEFAULT_CHUNKS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
