"""Pydantic models for LLM structured output and the FastAPI response contract."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ModelChoice = Literal["qwen", "gemini"]
DEFAULT_MODEL_CHOICE: ModelChoice = "qwen"


class HistoryTurn(BaseModel):
    """Prior conversation turn passed as context for follow-up questions."""

    question: str = Field(..., min_length=1, max_length=500)
    answer: str = Field(default="", max_length=2000)
    drugs: list[str] = Field(default_factory=list, max_length=2)


class LLMCitation(BaseModel):
    """Citation emitted by Gemini referencing a retrieved chunk_id and verbatim quote."""

    chunk_id: str
    quote: str


class LLMClaim(BaseModel):
    """A single clinical claim paired with one or more citations."""

    text: str
    citations: list[LLMCitation] = Field(default_factory=list)


class AnswerModel(BaseModel):
    """Structured JSON schema enforced on Gemini's response."""

    status: Literal["answered", "not_in_label"]
    summary: str = ""
    claims: list[LLMClaim] = Field(default_factory=list)


class Citation(BaseModel):
    """Verified citation returned to the client."""

    chunk_id: str
    drug_id: str
    section_number: str
    section_title: str
    page: int
    quote: str
    flagged: bool = False


class Claim(BaseModel):
    """Verified claim returned in AskResponse."""

    text: str
    citations: list[Citation] = Field(default_factory=list)


class BoxedWarningItem(BaseModel):
    """Boxed warning attached deterministically for any matched drug that has one."""

    drug_id: str
    text: str
    page: int


class LabelInfo(BaseModel):
    """Source label metadata for attribution and PDF linking."""

    drug_id: str
    manufacturer: str
    label_revision_date: str
    pdf_url: str


class AskResponse(BaseModel):
    """Full response returned by generate.answer() and POST /api/ask."""

    status: Literal["answered", "not_in_label", "drug_not_found", "low_confidence"]
    summary: str = ""
    claims: list[Claim] = Field(default_factory=list)
    boxed_warnings: list[BoxedWarningItem] = Field(default_factory=list)
    labels: list[LabelInfo] = Field(default_factory=list)
