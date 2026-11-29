"""Integration tests for FastAPI endpoints."""

from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

import chromadb
from fastapi.testclient import TestClient

from prescribing_drug_llm.api import create_app
from prescribing_drug_llm.build_index import COLLECTION_NAME, index_chunks
from prescribing_drug_llm.chunk import chunk_label
from prescribing_drug_llm.models import AnswerModel, LLMCitation, LLMClaim
from prescribing_drug_llm.parse import parse_label
from prescribing_drug_llm.retrieve import retrieve
from tests.test_retrieve import _StubEmbedder

FIXTURE_PDF = Path("tests/fixtures/apixaban.pdf")


class _StubModels:
    def __init__(self, payload: AnswerModel) -> None:
        self._payload = payload

    def generate_content(self, **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(text=self._payload.model_dump_json())


class _StubGeminiClient:
    def __init__(self, payload: AnswerModel) -> None:
        self.models = _StubModels(payload)


def _build_fixture_app(tmp_path: Path, payload: AnswerModel) -> TestClient:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "apixaban.pdf").write_bytes(FIXTURE_PDF.read_bytes())

    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("\n".join(c.model_dump_json() for c in chunks) + "\n", encoding="utf-8")

    client = chromadb.EphemeralClient()
    embedder = _StubEmbedder()
    index_chunks(chunks, client=client, embedder=embedder)
    collection = client.get_collection(name=COLLECTION_NAME)

    def _fixture_retriever(q: str) -> tuple[list, float | None]:
        return retrieve(
            q,
            matched_drugs=["apixaban"],
            collection=collection,
            embedder=embedder,
            top_k=len(chunks),
        )

    app = create_app(
        retriever=_fixture_retriever,
        gemini_client=_StubGeminiClient(payload),
        raw_dir=raw_dir,
        chunks_path=chunks_path,
    )
    return TestClient(app)


def test_drugs_endpoint_returns_28_entries(tmp_path: Path) -> None:
    """GET /api/drugs returns all 28 drugs with SPEC fields."""
    with _build_fixture_app(tmp_path, AnswerModel(status="not_in_label")) as client:
        resp = client.get("/api/drugs")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 28
        assert {
            "drug_id",
            "generic",
            "brands",
            "manufacturer",
            "label_revision_date",
            "pdf_url",
        } <= set(data[0].keys())


def test_ask_endpoint_answered_boxed_warning_and_no_query_logging(
    tmp_path: Path,
    caplog: object,
) -> None:
    """POST /api/ask returns cited answer + boxed warning and never logs the question."""
    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    sec21 = next(c for c in chunks if c.section_number == "2.1")
    quote = " ".join(sec21.text.split()[:8])

    payload = AnswerModel(
        status="answered",
        summary="Apixaban dosing summary.",
        claims=[
            LLMClaim(
                text="See Section 2.1.",
                citations=[LLMCitation(chunk_id=sec21.chunk_id, quote=quote)],
            )
        ],
    )
    secret_question = "apixaban dose for unique_sentinel_query_123?"
    with _build_fixture_app(tmp_path, payload) as client:
        with caplog.at_level(logging.DEBUG):  # type: ignore[attr-defined]
            resp = client.post("/api/ask", json={"question": secret_question})
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "answered"
        assert len(body["claims"]) == 1
        assert len(body["boxed_warnings"]) == 1
        assert body["boxed_warnings"][0]["drug_id"] == "apixaban"
        assert "unique_sentinel_query_123" not in caplog.text  # type: ignore[attr-defined]


def test_ask_validation_and_drug_not_found(tmp_path: Path) -> None:
    """Empty/too-long questions return 422 and unknown drugs return drug_not_found."""
    with _build_fixture_app(tmp_path, AnswerModel(status="not_in_label")) as client:
        assert client.post("/api/ask", json={"question": ""}).status_code == 422
        assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 422
        resp = client.post("/api/ask", json={"question": "What is the ibuprofen dose?"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "drug_not_found"


def test_label_page_png_and_404s(tmp_path: Path) -> None:
    """GET /api/labels/{drug_id}/pages/{n} returns PNG or 404 for bad drug/page."""
    with _build_fixture_app(tmp_path, AnswerModel(status="not_in_label")) as client:
        ok = client.get("/api/labels/apixaban/pages/1")
        assert ok.status_code == 200
        assert ok.headers["content-type"] == "image/png"
        assert ok.content.startswith(b"\x89PNG")

        assert client.get("/api/labels/unknown_drug/pages/1").status_code == 404
        assert client.get("/api/labels/apixaban/pages/0").status_code == 404
        assert client.get("/api/labels/apixaban/pages/999").status_code == 404
