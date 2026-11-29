"""Evaluation runner for rag-dense, rag-hybrid, and baseline systems."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types

from prescribing_drug_llm.generate import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_GROQ_MODEL,
    DEFAULT_GROQ_TIMEOUT_S,
    GROQ_API_URL,
    GeminiCallError,
    GroqCallError,
    LLMCallError,
    _strict_json_schema,
    answer,
)
from prescribing_drug_llm.models import AnswerModel, AskResponse, Claim, ModelChoice
from prescribing_drug_llm.retrieve import match_drugs, retrieve

SystemName = Literal["rag-dense", "rag-hybrid", "baseline"]
SplitName = Literal["dev", "test"]

DEFAULT_QUESTIONS_PATH = Path("eval/questions.jsonl")
DEFAULT_RESULTS_DIR = Path("eval/results")
CONFIG_VERSION = "v1"

_BASELINE_SYSTEM_PROMPT = (
    "Answer from your knowledge of the FDA label; say if you don't know. "
    "If you do not know or the question is off-label/not in the FDA label, "
    'return status="not_in_label", summary="", and claims=[].'
)


def _load_questions(questions_path: Path, split: str) -> list[dict[str, Any]]:
    """Load questions for the requested split from questions.jsonl."""
    items: list[dict[str, Any]] = []
    with questions_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if row.get("split") == split:
                items.append(row)
    return items


def _load_cache(cache_path: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Load cached eval records keyed by (system, config_version, question_id)."""
    cache: dict[tuple[str, str, str], dict[str, Any]] = {}
    if not cache_path.exists():
        return cache
    with cache_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            key = (str(rec["system"]), str(rec["config_version"]), str(rec["question_id"]))
            if not rec.get("error"):
                cache[key] = rec
    return cache


def _baseline_to_response(parsed: AnswerModel) -> AskResponse:
    if parsed.status == "not_in_label":
        return AskResponse(status="not_in_label")
    claims = [Claim(text=c.text, citations=[]) for c in parsed.claims]
    return AskResponse(status="answered", summary=parsed.summary, claims=claims)


def _run_baseline(question: str, client: Any, model_name: str) -> AskResponse:
    """Run Gemini with no retrieval using the SPEC baseline prompt."""
    try:
        response = client.models.generate_content(
            model=model_name,
            contents=f"Question: {question}",
            config=types.GenerateContentConfig(
                system_instruction=_BASELINE_SYSTEM_PROMPT,
                temperature=0.0,
                response_mime_type="application/json",
                response_json_schema=AnswerModel.model_json_schema(),
            ),
        )
        return _baseline_to_response(AnswerModel.model_validate_json(response.text or ""))
    except Exception as exc:
        raise GeminiCallError(f"Baseline generation failed: {exc}") from exc


def _run_baseline_groq(question: str, client: httpx.Client, model_name: str) -> AskResponse:
    """Run Groq/Qwen with no retrieval using the baseline prompt."""
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": _BASELINE_SYSTEM_PROMPT},
            {"role": "user", "content": f"Question: {question}"},
        ],
        "temperature": 0.0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "answer_model",
                "strict": True,
                "schema": _strict_json_schema(AnswerModel.model_json_schema()),
            },
        },
    }
    try:
        response = client.post(GROQ_API_URL, json=payload)
        response.raise_for_status()
        data = response.json()
        raw_text = data["choices"][0]["message"]["content"] or ""
        return _baseline_to_response(AnswerModel.model_validate_json(raw_text))
    except Exception as exc:
        raise GroqCallError(f"Groq baseline generation failed: {exc}") from exc


def _with_backoff(fn: Any, max_attempts: int = 5) -> Any:
    """Retry transient 429/5xx LLM errors with exponential backoff."""
    delay = 2.0
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except LLMCallError as exc:
            msg = str(exc)
            transient = any(
                code in msg
                for code in (
                    "429",
                    "502",
                    "503",
                    "504",
                    "RESOURCE_EXHAUSTED",
                    "UNAVAILABLE",
                    "rate_limit",
                )
            )
            if not transient or attempt == max_attempts:
                raise
            time.sleep(delay)
            delay *= 2.0


def run_eval(
    system: SystemName,
    split: SplitName,
    *,
    model: ModelChoice = "gemini",
    questions_path: Path = DEFAULT_QUESTIONS_PATH,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    config_version: str = CONFIG_VERSION,
    groq_client: httpx.Client | None = None,
) -> Path:
    """Run an evaluation split for one system and write {split}-{system}[-qwen].jsonl."""
    load_dotenv()
    questions = _load_questions(questions_path, split)
    results_dir.mkdir(parents=True, exist_ok=True)
    effective_system = system if model == "gemini" else f"{system}-qwen"
    cache_path = results_dir / "cache.jsonl"
    out_path = results_dir / f"{split}-{effective_system}.jsonl"
    cache = _load_cache(cache_path)

    api_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    client = genai.Client(api_key=api_key) if api_key else None

    groq_model = os.getenv("GROQ_MODEL") or DEFAULT_GROQ_MODEL
    owns_groq = model == "qwen" and groq_client is None
    active_groq = groq_client
    if owns_groq:
        groq_key = os.getenv("GROQ_API_KEY")
        if not groq_key:
            raise GroqCallError("GROQ_API_KEY is not set")
        active_groq = httpx.Client(
            timeout=DEFAULT_GROQ_TIMEOUT_S,
            headers={"Authorization": f"Bearer {groq_key}"},
        )

    records: list[dict[str, Any]] = []
    try:
        with cache_path.open("a", encoding="utf-8") as cache_f:
            for q in questions:
                qid = str(q["id"])
                key = (effective_system, config_version, qid)
                if key in cache:
                    records.append(cache[key])
                    continue

                top_score: float | None = None
                if system == "baseline":
                    if model == "qwen":
                        assert active_groq is not None
                        resp = _with_backoff(
                            lambda: _run_baseline_groq(q["question"], active_groq, groq_model)
                        )
                    else:
                        if client is None:
                            raise GeminiCallError("GEMINI_API_KEY is not set")
                        resp = _with_backoff(
                            lambda: _run_baseline(q["question"], client, gemini_model)
                        )
                elif system == "rag-dense":

                    def _dense_ret(text: str) -> tuple[list[Any], float | None]:
                        matched = match_drugs(text)
                        return retrieve(text, matched_drugs=matched)

                    resp = _with_backoff(
                        lambda: answer(
                            q["question"],
                            model=model,
                            client=client,
                            groq_client=active_groq,
                            retriever=_dense_ret,
                        )
                    )
                else:
                    captured_score: list[float | None] = [None]

                    def _hybrid_ret(text: str) -> tuple[list[Any], float | None]:
                        matched = match_drugs(text)
                        chunks, score = retrieve(text, matched_drugs=matched, mode="hybrid")
                        captured_score[0] = score
                        return chunks, score

                    resp = _with_backoff(
                        lambda: answer(
                            q["question"],
                            model=model,
                            client=client,
                            groq_client=active_groq,
                            retriever=_hybrid_ret,
                        )
                    )
                    top_score = captured_score[0]

                rec = {
                    "question_id": qid,
                    "split": split,
                    "category": q.get("category", ""),
                    "system": effective_system,
                    "config_version": config_version,
                    "top_rerank_score": top_score,
                    "response": resp.model_dump(),
                }
                cache_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                cache_f.flush()
                cache[key] = rec
                records.append(rec)
    finally:
        if owns_groq and active_groq is not None:
            active_groq.close()

    with out_path.open("w", encoding="utf-8") as out_f:
        for rec in records:
            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return out_path


def main() -> int:
    """CLI entry point for eval.run."""
    parser = argparse.ArgumentParser(description="Run evaluation split for a system.")
    parser.add_argument("--system", choices=["rag-dense", "rag-hybrid", "baseline"], required=True)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--model", choices=["gemini", "qwen"], default="gemini")
    args = parser.parse_args()
    out = run_eval(args.system, args.split, model=args.model)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
