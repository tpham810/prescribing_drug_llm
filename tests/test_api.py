"""Integration tests for FastAPI endpoints."""

from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

import chromadb
import httpx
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


def _make_stub_groq_client(
    payload: AnswerModel,
    *,
    calls: list[httpx.Request] | None = None,
    error_message: str | None = None,
) -> httpx.Client:
    def _handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request)
        if error_message is not None:
            raise RuntimeError(error_message)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": payload.model_dump_json(),
                        }
                    }
                ]
            },
        )

    return httpx.Client(transport=httpx.MockTransport(_handler))


def _build_fixture_app(
    tmp_path: Path,
    payload: AnswerModel,
    *,
    gemini_client: object | None = None,
    groq_client: httpx.Client | None = None,
) -> TestClient:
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
        gemini_client=gemini_client if gemini_client is not None else _StubGeminiClient(payload),
        groq_client=groq_client if groq_client is not None else _make_stub_groq_client(payload),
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


class _FailingModels:
    def generate_content(self, **kwargs: object) -> object:
        raise RuntimeError("INTERNAL_SECRET_UPSTREAM_DETAIL")


class _FailingGeminiClient:
    def __init__(self) -> None:
        self.models = _FailingModels()


def test_api_responses_include_security_headers(tmp_path: Path) -> None:
    """All API responses include standard security headers."""
    expected_headers = {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
        "content-security-policy": "default-src 'none'",
    }
    with _build_fixture_app(tmp_path, AnswerModel(status="not_in_label")) as client:
        for resp in (
            client.get("/api/drugs"),
            client.post("/api/ask", json={"question": "What is the ibuprofen dose?"}),
            client.get("/api/labels/apixaban/pages/1"),
        ):
            for header, value in expected_headers.items():
                assert resp.headers.get(header) == value


def test_ask_sanitizes_gemini_error_on_503_and_does_not_log_question(
    tmp_path: Path,
    caplog: object,
) -> None:
    """POST /api/ask returns generic 503 detail on Gemini failure without leaking internals."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "apixaban.pdf").write_bytes(FIXTURE_PDF.read_bytes())

    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("\n".join(c.model_dump_json() for c in chunks) + "\n", encoding="utf-8")

    app = create_app(
        retriever=lambda q: (chunks[:1], None),
        gemini_client=_FailingGeminiClient(),
        raw_dir=raw_dir,
        chunks_path=chunks_path,
    )
    with TestClient(app) as client:
        with caplog.at_level(logging.DEBUG):  # type: ignore[attr-defined]
            resp = client.post(
                "/api/ask",
                json={"question": "apixaban unique_503_sentinel?", "model": "gemini"},
            )
        assert resp.status_code == 503
        assert "INTERNAL_SECRET_UPSTREAM_DETAIL" not in resp.text
        assert (
            resp.json()["detail"]
            == "Answer generation is temporarily unavailable. Please try again."
        )
        assert "unique_503_sentinel" not in caplog.text  # type: ignore[attr-defined]


def test_ask_rejects_more_than_two_drugs_with_422(tmp_path: Path) -> None:
    """POST /api/ask returns 422 when more than 2 drugs are matched."""
    with _build_fixture_app(tmp_path, AnswerModel(status="not_in_label")) as client:
        resp = client.post(
            "/api/ask",
            json={"question": "Compare apixaban, warfarin, and lisinopril"},
        )
        assert resp.status_code == 422


def test_ask_serves_from_preloaded_state_without_rereading_disk(tmp_path: Path) -> None:
    """POST /api/ask uses preloaded drug metadata and boxed warnings from lifespan."""
    tmp_csv = tmp_path / "drugs.csv"
    tmp_csv.write_text(Path("data/drugs.csv").read_text(encoding="utf-8"), encoding="utf-8")

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "apixaban.pdf").write_bytes(FIXTURE_PDF.read_bytes())

    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("\n".join(c.model_dump_json() for c in chunks) + "\n", encoding="utf-8")

    sec21 = next(c for c in chunks if c.section_number == "2.1")
    quote = " ".join(sec21.text.split()[:8])
    payload = AnswerModel(
        status="answered",
        summary="",
        claims=[
            LLMClaim(
                text="See Section 2.1.",
                citations=[LLMCitation(chunk_id=sec21.chunk_id, quote=quote)],
            )
        ],
    )

    app = create_app(
        retriever=lambda q: ([sec21], None),
        gemini_client=_StubGeminiClient(payload),
        groq_client=_make_stub_groq_client(payload),
        csv_path=tmp_csv,
        raw_dir=raw_dir,
        chunks_path=chunks_path,
    )
    with TestClient(app) as client:
        tmp_csv.unlink()
        chunks_path.unlink()
        resp = client.post("/api/ask", json={"question": "What is the apixaban dose?"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "answered"
        assert len(body["boxed_warnings"]) == 1
        assert len(body["labels"]) == 1


def test_ask_defaults_to_qwen_and_allows_selecting_gemini(tmp_path: Path) -> None:
    """POST /api/ask uses Qwen/Groq by default, supports gemini, and rejects unknown models."""
    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    sec21 = next(c for c in chunks if c.section_number == "2.1")
    quote = " ".join(sec21.text.split()[:8])
    payload = AnswerModel(
        status="answered",
        summary="",
        claims=[
            LLMClaim(
                text="See Section 2.1.",
                citations=[LLMCitation(chunk_id=sec21.chunk_id, quote=quote)],
            )
        ],
    )

    groq_calls: list[httpx.Request] = []
    gemini_calls: list[dict[str, object]] = []

    class _CountingGeminiClient:
        def __init__(self) -> None:
            self.models = self

        def generate_content(self, **kwargs: object) -> SimpleNamespace:
            gemini_calls.append(kwargs)
            return SimpleNamespace(text=payload.model_dump_json())

    with _build_fixture_app(
        tmp_path,
        payload,
        gemini_client=_CountingGeminiClient(),
        groq_client=_make_stub_groq_client(payload, calls=groq_calls),
    ) as client:
        default_resp = client.post("/api/ask", json={"question": "What is the apixaban dose?"})
        assert default_resp.status_code == 200
        assert default_resp.json()["status"] == "answered"
        assert len(groq_calls) == 1
        assert len(gemini_calls) == 0

        gemini_resp = client.post(
            "/api/ask",
            json={"question": "What is the apixaban dose?", "model": "gemini"},
        )
        assert gemini_resp.status_code == 200
        assert gemini_resp.json()["status"] == "answered"
        assert len(groq_calls) == 1
        assert len(gemini_calls) == 1

        qwen_resp = client.post(
            "/api/ask",
            json={"question": "What is the apixaban dose?", "model": "qwen"},
        )
        assert qwen_resp.status_code == 200
        assert len(groq_calls) == 2

        invalid_resp = client.post(
            "/api/ask",
            json={"question": "What is the apixaban dose?", "model": "unknown"},
        )
        assert invalid_resp.status_code == 422


def test_ask_sanitizes_groq_error_on_503_and_does_not_log_question(
    tmp_path: Path,
    caplog: object,
) -> None:
    """POST /api/ask returns generic 503 detail on Groq failure without leaking internals."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "apixaban.pdf").write_bytes(FIXTURE_PDF.read_bytes())

    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("\n".join(c.model_dump_json() for c in chunks) + "\n", encoding="utf-8")

    app = create_app(
        retriever=lambda q: (chunks[:1], None),
        groq_client=_make_stub_groq_client(
            AnswerModel(status="not_in_label"),
            error_message="GROQ_SECRET_UPSTREAM_DETAIL",
        ),
        raw_dir=raw_dir,
        chunks_path=chunks_path,
    )
    with TestClient(app) as client:
        with caplog.at_level(logging.DEBUG):  # type: ignore[attr-defined]
            resp = client.post(
                "/api/ask",
                json={"question": "apixaban groq_503_sentinel?"},
            )
        assert resp.status_code == 503
        assert "GROQ_SECRET_UPSTREAM_DETAIL" not in resp.text
        assert (
            resp.json()["detail"]
            == "Answer generation is temporarily unavailable. Please try again."
        )
        assert "groq_503_sentinel" not in caplog.text  # type: ignore[attr-defined]


def test_ask_rate_limit_returns_429_with_retry_after(tmp_path: Path) -> None:
    """POST /api/ask returns 429 with Retry-After when the per-client limit is exceeded."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "apixaban.pdf").write_bytes(FIXTURE_PDF.read_bytes())

    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("\n".join(c.model_dump_json() for c in chunks) + "\n", encoding="utf-8")

    payload = AnswerModel(status="not_in_label")
    app = create_app(
        retriever=lambda q: (chunks[:1], None),
        groq_client=_make_stub_groq_client(payload),
        raw_dir=raw_dir,
        chunks_path=chunks_path,
        ask_rate_limit=2,
        rate_limit_window_s=60.0,
    )
    with TestClient(app) as client:
        for _ in range(2):
            ok = client.post("/api/ask", json={"question": "apixaban dose?"})
            assert ok.status_code == 200
        limited = client.post("/api/ask", json={"question": "apixaban dose?"})
        assert limited.status_code == 429
        assert int(limited.headers["retry-after"]) >= 1


def test_label_page_rate_limit_returns_429_with_retry_after(tmp_path: Path) -> None:
    """GET /api/labels/{drug_id}/pages/{page_num} returns 429 when rate limit is exceeded."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "apixaban.pdf").write_bytes(FIXTURE_PDF.read_bytes())

    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("\n".join(c.model_dump_json() for c in chunks) + "\n", encoding="utf-8")

    app = create_app(
        retriever=lambda q: (chunks[:1], None),
        groq_client=_make_stub_groq_client(AnswerModel(status="not_in_label")),
        raw_dir=raw_dir,
        chunks_path=chunks_path,
        page_rate_limit=2,
        rate_limit_window_s=60.0,
    )
    with TestClient(app) as client:
        for _ in range(2):
            ok = client.get("/api/labels/apixaban/pages/1")
            assert ok.status_code == 200
        limited = client.get("/api/labels/apixaban/pages/1")
        assert limited.status_code == 429
        assert int(limited.headers["retry-after"]) >= 1


def test_lifespan_manages_shared_groq_client(tmp_path: Path, monkeypatch: object) -> None:
    """lifespan creates a shared Groq httpx.Client when GROQ_API_KEY is set and closes it."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "apixaban.pdf").write_bytes(FIXTURE_PDF.read_bytes())

    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("\n".join(c.model_dump_json() for c in chunks) + "\n", encoding="utf-8")

    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")  # type: ignore[attr-defined]
    app = create_app(
        retriever=lambda q: (chunks[:1], None),
        raw_dir=raw_dir,
        chunks_path=chunks_path,
    )
    with TestClient(app):
        shared_client = app.state.groq_client
        assert isinstance(shared_client, httpx.Client)
        assert shared_client.headers["authorization"] == "Bearer test-groq-key"
        assert not shared_client.is_closed
    assert shared_client.is_closed


def test_ask_endpoint_followup_with_history_and_context_drugs(tmp_path: Path) -> None:
    """POST /api/ask carries over context_drugs and passes history to the LLM."""
    parsed = parse_label(FIXTURE_PDF, drug_id="apixaban", extract_tables=False)
    chunks = chunk_label(parsed, label_revision_date="2026-11")
    sec21 = next(c for c in chunks if c.section_number == "2.1")
    quote = " ".join(sec21.text.split()[:8])
    payload = AnswerModel(
        status="answered",
        summary="",
        claims=[
            LLMClaim(
                text="See Section 2.1.",
                citations=[LLMCitation(chunk_id=sec21.chunk_id, quote=quote)],
            )
        ],
    )
    calls: list[httpx.Request] = []
    groq_client = _make_stub_groq_client(payload, calls=calls)

    with _build_fixture_app(tmp_path, payload, groq_client=groq_client) as client:
        resp = client.post(
            "/api/ask",
            json={
                "question": "What about in renal impairment?",
                "history": [
                    {
                        "question": "What is the apixaban dose?",
                        "answer": "5 mg twice daily.",
                        "drugs": ["apixaban"],
                    }
                ],
                "context_drugs": ["apixaban"],
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "answered"
        assert [lbl["drug_id"] for lbl in body["labels"]] == ["apixaban"]
        assert len(body["boxed_warnings"]) == 1
        assert len(calls) == 1
        assert b"<conversation_history>" in calls[0].content


def test_ask_endpoint_rejects_unknown_context_drug_with_422(tmp_path: Path) -> None:
    """POST /api/ask returns 422 when context_drugs contains an unknown drug_id."""
    payload = AnswerModel(status="not_in_label")
    with _build_fixture_app(tmp_path, payload) as client:
        resp = client.post(
            "/api/ask",
            json={
                "question": "What about in renal impairment?",
                "context_drugs": ["ibuprofen"],
            },
        )
        assert resp.status_code == 422
