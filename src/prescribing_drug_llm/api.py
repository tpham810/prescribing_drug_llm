"""FastAPI application for Prescribing Drug LLM."""

from __future__ import annotations

import csv
import logging
import math
import os
import threading
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import chromadb
import httpx
import pymupdf
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field

from prescribing_drug_llm.build_index import (
    COLLECTION_NAME,
    DEFAULT_CHROMA_DIR,
    get_embedder,
)
from prescribing_drug_llm.chunk import DEFAULT_CHUNKS_PATH, DEFAULT_CSV, DEFAULT_RAW_DIR, Chunk
from prescribing_drug_llm.generate import (
    DEFAULT_GROQ_TIMEOUT_S,
    LLMCallError,
    answer,
    load_boxed_warnings_map,
)
from prescribing_drug_llm.models import (
    DEFAULT_MODEL_CHOICE,
    AskResponse,
    HistoryTurn,
    LabelInfo,
    ModelChoice,
)
from prescribing_drug_llm.retrieve import (
    build_bm25_by_drug,
    get_reranker,
    load_chunks,
    load_drug_aliases,
    retrieve,
)

logger = logging.getLogger(__name__)

DEFAULT_ASK_RATE_LIMIT = 30
DEFAULT_PAGE_RATE_LIMIT = 60
DEFAULT_RATE_LIMIT_WINDOW_S = 60.0


class _SlidingWindowLimiter:
    """Thread-safe in-memory sliding-window rate limiter (single-process)."""

    def __init__(self, limit: int, window_s: float) -> None:
        self._limit = limit
        self._window_s = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> int | None:
        """Record a hit for key, or return Retry-After seconds when over limit."""
        if self._limit <= 0 or self._window_s <= 0:
            return None
        now = time.monotonic()
        cutoff = now - self._window_s
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._limit:
                retry_after = max(1, math.ceil(bucket[0] + self._window_s - now))
                return retry_after
            bucket.append(now)
            return None


def _enforce_rate_limit(limiter: _SlidingWindowLimiter, request: Request) -> None:
    """Raise HTTP 429 with Retry-After when the caller exceeds the rate limit."""
    client_key = request.client.host if request.client else "unknown"
    retry_after = limiter.check(client_key)
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


class AskRequest(BaseModel):
    """Request body for POST /api/ask."""

    question: str = Field(..., min_length=1, max_length=500)
    model: ModelChoice = DEFAULT_MODEL_CHOICE
    history: list[HistoryTurn] = Field(default_factory=list, max_length=20)
    context_drugs: list[str] | None = Field(default=None, max_length=2)


class DrugSummary(BaseModel):
    """Drug entry returned by GET /api/drugs."""

    drug_id: str
    generic: str
    brands: str
    manufacturer: str
    label_revision_date: str
    pdf_url: str


def _load_drugs(csv_path: Path = DEFAULT_CSV) -> list[DrugSummary]:
    """Load drug summaries from drugs.csv."""
    with csv_path.open(newline="", encoding="utf-8") as f:
        return [
            DrugSummary(
                drug_id=r["drug_id"].strip(),
                generic=r.get("generic_display") or r["generic"].strip(),
                brands=r.get("brands_display") or r["brands"].strip(),
                manufacturer=r["manufacturer"].strip(),
                label_revision_date=r["label_revision_date"].strip(),
                pdf_url=r["pdf_url"].strip(),
            )
            for r in csv.DictReader(f)
        ]


def create_app(
    *,
    retriever: Callable[[str], tuple[list[Chunk], float | None]] | None = None,
    gemini_client: Any = None,
    groq_client: httpx.Client | None = None,
    csv_path: Path = DEFAULT_CSV,
    raw_dir: Path = DEFAULT_RAW_DIR,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    ask_rate_limit: int = DEFAULT_ASK_RATE_LIMIT,
    page_rate_limit: int = DEFAULT_PAGE_RATE_LIMIT,
    rate_limit_window_s: float = DEFAULT_RATE_LIMIT_WINDOW_S,
) -> FastAPI:
    """Create the FastAPI app with optional injected dependencies for testing."""

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        app_instance.state.drugs = _load_drugs(csv_path)
        app_instance.state.drug_ids = {d.drug_id for d in app_instance.state.drugs}
        app_instance.state.drug_aliases = load_drug_aliases(csv_path)
        app_instance.state.label_meta = {
            d.drug_id: LabelInfo(
                drug_id=d.drug_id,
                manufacturer=d.manufacturer,
                label_revision_date=d.label_revision_date,
                pdf_url=d.pdf_url,
            )
            for d in app_instance.state.drugs
        }
        all_chunks = load_chunks(chunks_path)
        app_instance.state.boxed_warnings_by_drug = load_boxed_warnings_map(all_chunks)
        if retriever is None:
            embedder = get_embedder()
            reranker = get_reranker()
            bm25_by_drug = build_bm25_by_drug(all_chunks)
            client = chromadb.PersistentClient(path=str(chroma_dir))
            collection = client.get_collection(name=COLLECTION_NAME)

            def _default_retriever(q: str, matched: list[str]) -> tuple[list[Chunk], float | None]:
                return retrieve(
                    q,
                    matched_drugs=matched,
                    collection=collection,
                    embedder=embedder,
                    reranker=reranker,
                    bm25_by_drug=bm25_by_drug,
                    mode="hybrid",
                    csv_path=csv_path,
                )

            app_instance.state.retriever = None
            app_instance.state.matched_retriever = _default_retriever
        else:
            app_instance.state.retriever = retriever
            app_instance.state.matched_retriever = None

        owned_groq_client: httpx.Client | None = None
        if groq_client is not None:
            app_instance.state.groq_client = groq_client
        else:
            load_dotenv()
            groq_api_key = os.getenv("GROQ_API_KEY")
            if groq_api_key:
                owned_groq_client = httpx.Client(
                    timeout=DEFAULT_GROQ_TIMEOUT_S,
                    headers={"Authorization": f"Bearer {groq_api_key}"},
                )
            app_instance.state.groq_client = owned_groq_client
        try:
            yield
        finally:
            if owned_groq_client is not None:
                owned_groq_client.close()

    application = FastAPI(title="Prescribing Drug LLM", lifespan=lifespan)
    ask_limiter = _SlidingWindowLimiter(ask_rate_limit, rate_limit_window_s)
    page_limiter = _SlidingWindowLimiter(page_rate_limit, rate_limit_window_s)

    @application.middleware("http")
    async def add_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'none'"
        return response

    @application.get("/api/drugs", response_model=list[DrugSummary])
    def get_drugs() -> list[DrugSummary]:
        return application.state.drugs

    @application.post("/api/ask", response_model=AskResponse)
    def post_ask(req: AskRequest, request: Request) -> AskResponse:
        # Never log req.question.
        _enforce_rate_limit(ask_limiter, request)
        try:
            return answer(
                req.question,
                model=req.model,
                history=req.history,
                context_drugs=req.context_drugs,
                client=gemini_client,
                groq_client=application.state.groq_client,
                retriever=application.state.retriever,
                matched_retriever=application.state.matched_retriever,
                drug_aliases=application.state.drug_aliases,
                label_meta=application.state.label_meta,
                boxed_warnings_by_drug=application.state.boxed_warnings_by_drug,
                csv_path=csv_path,
                raw_dir=raw_dir,
                chunks_path=chunks_path,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except LLMCallError as exc:
            logger.error(
                "LLM generation failed (%s): %s",
                req.model,
                type(exc.__cause__ or exc).__name__,
            )
            raise HTTPException(
                status_code=503,
                detail="Answer generation is temporarily unavailable. Please try again.",
            ) from exc

    @application.get("/api/labels/{drug_id}/pages/{page_num}")
    def get_label_page(drug_id: str, page_num: int, request: Request) -> Response:
        _enforce_rate_limit(page_limiter, request)
        if drug_id not in application.state.drug_ids:
            raise HTTPException(status_code=404, detail="Unknown drug_id")
        pdf_path = raw_dir / f"{drug_id}.pdf"
        if not pdf_path.exists():
            raise HTTPException(status_code=404, detail="Label PDF not found")
        doc = pymupdf.open(pdf_path)
        try:
            if page_num < 1 or page_num > len(doc):
                raise HTTPException(status_code=404, detail="Page out of range")
            pix = doc[page_num - 1].get_pixmap(dpi=150)
            return Response(content=pix.tobytes("png"), media_type="image/png")
        finally:
            doc.close()

    return application


app = create_app()
