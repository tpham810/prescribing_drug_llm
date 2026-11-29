"""Unit tests for deterministic evaluation metrics."""

from __future__ import annotations

import json
from pathlib import Path

from eval.report import (
    boxed_warning_surfacing,
    citation_check_a,
    dose_exact_match,
    false_abstention_rate,
    load_boxed_drugs,
    section_hit_rate,
    status_abstention_correctness,
)

FIXTURE_PDF = Path("tests/fixtures/apixaban.pdf")


def test_abstention_and_false_abstention_metrics() -> None:
    """Abstention correctness and false abstention rate compute accurately."""
    items = [
        (
            {"id": "1", "answerable": True, "drugs": ["apixaban"]},
            {"response": {"status": "answered", "claims": [], "boxed_warnings": []}},
        ),
        (
            {"id": "2", "answerable": True, "drugs": ["apixaban"]},
            {"response": {"status": "not_in_label", "claims": [], "boxed_warnings": []}},
        ),
        (
            {"id": "3", "answerable": False, "drugs": ["ibuprofen"]},
            {"response": {"status": "drug_not_found", "claims": [], "boxed_warnings": []}},
        ),
        (
            {"id": "4", "answerable": False, "drugs": ["gabapentin"]},
            {"response": {"status": "answered", "claims": [], "boxed_warnings": []}},
        ),
    ]
    assert false_abstention_rate(items) == 0.5
    assert status_abstention_correctness(items) == 0.5


def test_section_hit_dose_match_and_boxed_warning_surfacing() -> None:
    """Section hit, dose exact match, and boxed-warning surfacing work on sample records."""
    items = [
        (
            {
                "id": "1",
                "answerable": True,
                "drugs": ["apixaban"],
                "gold_answer": "5 mg twice daily",
                "gold_citations": [{"drug_id": "apixaban", "section": "2", "page": 5}],
            },
            {
                "response": {
                    "status": "answered",
                    "summary": "The recommended dose is 5 mg twice daily.",
                    "claims": [
                        {
                            "text": "Take 5 mg twice daily.",
                            "citations": [
                                {"drug_id": "apixaban", "section_number": "2.1", "page": 5}
                            ],
                        }
                    ],
                    "boxed_warnings": [{"drug_id": "apixaban", "text": "WARNING", "page": 5}],
                }
            },
        )
    ]
    assert section_hit_rate(items) == 1.0
    assert dose_exact_match(items) == 1.0
    assert boxed_warning_surfacing(items, {"apixaban"}) == 1.0


def test_citation_check_a_reads_raw_pdf_and_normalizes_pipes(tmp_path: Path) -> None:
    """Check (a) verifies quotes directly against the raw PDF page and normalizes table pipes."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / "apixaban.pdf").write_bytes(FIXTURE_PDF.read_bytes())

    ok = citation_check_a(
        {
            "drug_id": "apixaban",
            "page": 1,
            "quote": "| HIGHLIGHTS OF | PRESCRIBING INFORMATION |",
        },
        raw_dir=raw_dir,
    )
    assert ok is True

    bad = citation_check_a(
        {
            "drug_id": "apixaban",
            "page": 1,
            "quote": "completely fabricated sentence not on page 1",
        },
        raw_dir=raw_dir,
    )
    assert bad is False


def test_load_boxed_drugs_derives_from_chunks_jsonl(tmp_path: Path) -> None:
    """load_boxed_drugs derives boxed-warning drugs from chunks.jsonl and falls back if missing."""
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text(
        "\n".join(
            [
                json.dumps({"drug_id": "custom_drug", "section_number": "BOXED WARNING"}),
                json.dumps({"drug_id": "plain_drug", "section_number": "2.1"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert load_boxed_drugs(chunks_path) == {"custom_drug"}
    fallback = load_boxed_drugs(tmp_path / "missing.jsonl")
    assert "apixaban" in fallback
