"""Deterministic quote normalization, page resolution, and claim verification."""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf

from prescribing_drug_llm.chunk import DEFAULT_RAW_DIR, Chunk
from prescribing_drug_llm.models import Citation, Claim, LLMCitation, LLMClaim

_HYPHEN_BREAK_RE = re.compile(r"-\s+")
_WHITESPACE_RE = re.compile(r"\s+")
_TRANS_TABLE = str.maketrans(
    {
        "\u201c": '"',
        "\u201d": '"',
        "\u2018": "'",
        "\u2019": "'",
        "\u2013": "-",
        "\u2014": "-",
        "\u00ad": "",
    }
)


def normalize(text: str) -> str:
    """Normalize quotes, dashes, line-break hyphenation, whitespace, and case."""
    cleaned = text.translate(_TRANS_TABLE)
    cleaned = _HYPHEN_BREAK_RE.sub("", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip().lower()
    return cleaned


def resolve_page(quote: str, chunk: Chunk, raw_dir: Path = DEFAULT_RAW_DIR) -> int:
    """Resolve the specific 1-indexed PDF page containing quote within a chunk."""
    if chunk.page_start >= chunk.page_end:
        return chunk.page_start
    pdf_path = raw_dir / f"{chunk.drug_id}.pdf"
    if not pdf_path.exists():
        return chunk.page_start
    norm_quote = normalize(quote)
    if not norm_quote:
        return chunk.page_start

    doc = pymupdf.open(pdf_path)
    try:
        for page_num in range(chunk.page_start, min(chunk.page_end, len(doc)) + 1):
            page_text = normalize(doc[page_num - 1].get_text())
            if norm_quote in page_text:
                return page_num
    finally:
        doc.close()
    return chunk.page_start


def verify_citation(
    citation: LLMCitation,
    retrieved: dict[str, Chunk],
    raw_dir: Path = DEFAULT_RAW_DIR,
) -> Citation:
    """Flag a citation whose quote is not literally in the cited retrieved chunk."""
    chunk = retrieved.get(citation.chunk_id)
    norm_quote = normalize(citation.quote)
    ok = chunk is not None and bool(norm_quote) and norm_quote in normalize(chunk.text)

    if chunk is None:
        return Citation(
            chunk_id=citation.chunk_id,
            drug_id="",
            section_number="",
            section_title="",
            page=1,
            quote=citation.quote,
            flagged=True,
        )

    page = resolve_page(citation.quote, chunk, raw_dir=raw_dir) if ok else chunk.page_start
    return Citation(
        chunk_id=citation.chunk_id,
        drug_id=chunk.drug_id,
        section_number=chunk.section_number,
        section_title=chunk.section_title,
        page=page,
        quote=citation.quote,
        flagged=not ok,
    )


def verify_claims(
    llm_claims: list[LLMClaim],
    retrieved: dict[str, Chunk],
    raw_dir: Path = DEFAULT_RAW_DIR,
) -> list[Claim]:
    """Verify all claims and drop any claim that has no unflagged citation."""
    verified: list[Claim] = []
    for item in llm_claims:
        cits = [verify_citation(c, retrieved, raw_dir=raw_dir) for c in item.citations]
        if any(not c.flagged for c in cits):
            verified.append(Claim(text=item.text, citations=cits))
    return verified
