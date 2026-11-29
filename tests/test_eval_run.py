"""Unit tests for eval.run and eval.report Groq/Qwen support."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from eval.report import generate_summary
from eval.run import _with_backoff, run_eval
from prescribing_drug_llm.chunk import Chunk
from prescribing_drug_llm.generate import DEFAULT_GROQ_MODEL, GroqCallError
from prescribing_drug_llm.models import AnswerModel, AskResponse, Claim, LLMCitation, LLMClaim


def _write_questions(path: Path) -> None:
    q = {
        "id": "d01",
        "split": "dev",
        "category": "single_fact",
        "question": "What is the apixaban dose?",
        "drugs": ["apixaban"],
        "answerable": True,
        "gold_answer": "5 mg twice daily.",
        "key_facts": ["5 mg", "twice daily"],
        "gold_citations": [{"drug_id": "apixaban", "section": "2.1", "page": 3}],
    }
    path.write_text(json.dumps(q) + "\n", encoding="utf-8")


def _make_groq_client(
    payload: AnswerModel,
    calls: list[httpx.Request],
) -> httpx.Client:
    def _handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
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


def test_run_eval_qwen_baseline_calls_groq_and_writes_qwen_jsonl(tmp_path: Path) -> None:
    """run_eval('baseline', 'dev', model='qwen') calls Groq and writes dev-baseline-qwen.jsonl."""
    q_path = tmp_path / "questions.jsonl"
    _write_questions(q_path)
    results_dir = tmp_path / "results"
    calls: list[httpx.Request] = []
    payload = AnswerModel(
        status="answered",
        summary="",
        claims=[LLMClaim(text="5 mg twice daily.", citations=[])],
    )
    groq_client = _make_groq_client(payload, calls)

    out_path = run_eval(
        "baseline",
        "dev",
        model="qwen",
        questions_path=q_path,
        results_dir=results_dir,
        groq_client=groq_client,
    )

    assert out_path == results_dir / "dev-baseline-qwen.jsonl"
    assert out_path.exists()
    assert len(calls) == 1
    body = json.loads(calls[0].content)
    assert body["model"] == DEFAULT_GROQ_MODEL
    assert body["response_format"]["json_schema"]["strict"] is True

    rec = json.loads(out_path.read_text(encoding="utf-8").strip())
    assert rec["system"] == "baseline-qwen"
    assert rec["response"]["status"] == "answered"
    assert rec["response"]["claims"][0]["citations"] == []


def test_run_eval_qwen_rag_hybrid_passes_qwen_and_caches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """run_eval('rag-hybrid', 'dev', model='qwen') uses model='qwen' and writes -qwen.jsonl."""
    q_path = tmp_path / "questions.jsonl"
    _write_questions(q_path)
    results_dir = tmp_path / "results"

    chunk = Chunk(
        chunk_id="apixaban-2.1-001",
        drug_id="apixaban",
        section_number="2.1",
        section_title="Recommended Dose",
        page_start=3,
        page_end=3,
        is_table=False,
        label_revision_date="2026-11",
        text="The recommended dose is 5 mg orally twice daily.",
    )
    monkeypatch.setattr("eval.run.match_drugs", lambda q: ["apixaban"])
    monkeypatch.setattr("eval.run.retrieve", lambda q, matched_drugs, mode="dense": ([chunk], 1.5))

    seen_models: list[str] = []

    def _fake_answer(question: str, **kwargs: object) -> AskResponse:
        seen_models.append(str(kwargs.get("model")))
        retriever = kwargs.get("retriever")
        if callable(retriever):
            retriever(question)
        return AskResponse(status="answered", claims=[Claim(text="5 mg twice daily.")])

    monkeypatch.setattr("eval.run.answer", _fake_answer)

    calls: list[httpx.Request] = []
    groq_client = _make_groq_client(
        AnswerModel(
            status="answered",
            claims=[
                LLMClaim(
                    text="5 mg twice daily.",
                    citations=[
                        LLMCitation(chunk_id=chunk.chunk_id, quote="5 mg orally twice daily")
                    ],
                )
            ],
        ),
        calls,
    )

    out_path = run_eval(
        "rag-hybrid",
        "dev",
        model="qwen",
        questions_path=q_path,
        results_dir=results_dir,
        groq_client=groq_client,
    )

    assert out_path == results_dir / "dev-rag-hybrid-qwen.jsonl"
    assert seen_models == ["qwen"]
    rec = json.loads(out_path.read_text(encoding="utf-8").strip())
    assert rec["system"] == "rag-hybrid-qwen"
    assert rec["top_rerank_score"] == 1.5


def test_with_backoff_retries_groq_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """_with_backoff retries transient GroqCallError (429) and returns on success."""
    monkeypatch.setattr("eval.run.time.sleep", lambda _: None)
    attempts = 0

    def _flaky() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise GroqCallError("429 Too Many Requests")
        return "ok"

    assert _with_backoff(_flaky) == "ok"
    assert attempts == 2


def test_generate_summary_includes_qwen_systems(tmp_path: Path) -> None:
    """generate_summary includes both Gemini and Qwen system rows when present."""
    q_path = tmp_path / "questions.jsonl"
    _write_questions(q_path)
    results_dir = tmp_path / "results"
    results_dir.mkdir()

    for sys_name in ("rag-hybrid", "rag-hybrid-qwen"):
        rec = {
            "question_id": "d01",
            "split": "dev",
            "category": "single_fact",
            "system": sys_name,
            "config_version": "v1",
            "response": {"status": "answered", "summary": "", "claims": [], "boxed_warnings": []},
        }
        (results_dir / f"dev-{sys_name}.jsonl").write_text(
            json.dumps(rec) + "\n",
            encoding="utf-8",
        )

    md = generate_summary(
        split="dev",
        questions_path=q_path,
        results_dir=results_dir,
        use_judge=False,
    )
    assert "| rag-hybrid |" in md
    assert "| rag-hybrid-qwen |" in md
