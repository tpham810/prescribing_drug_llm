"""Evaluation runner for rag-dense, rag-hybrid, and baseline systems."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from google import genai
from google.genai import types

from prescribing_drug_llm.generate import DEFAULT_GEMINI_MODEL, GeminiCallError, answer
from prescribing_drug_llm.models import AnswerModel, AskResponse, Claim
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
        parsed = AnswerModel.model_validate_json(response.text or "")
        if parsed.status == "not_in_label":
            return AskResponse(status="not_in_label")
        claims = [Claim(text=c.text, citations=[]) for c in parsed.claims]
        return AskResponse(status="answered", summary=parsed.summary, claims=claims)
    except Exception as exc:
        raise GeminiCallError(f"Baseline generation failed: {exc}") from exc


def _with_backoff(fn: Any, max_attempts: int = 5) -> Any:
    """Retry transient 429/503 Gemini errors with exponential backoff."""
    delay = 2.0
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except GeminiCallError as exc:
            msg = str(exc)
            transient = any(
                code in msg for code in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE")
            )
            if not transient or attempt == max_attempts:
                raise
            time.sleep(delay)
            delay *= 2.0


def run_eval(
    system: SystemName,
    split: SplitName,
    *,
    questions_path: Path = DEFAULT_QUESTIONS_PATH,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    config_version: str = CONFIG_VERSION,
) -> Path:
    """Run an evaluation split for one system and write {split}-{system}.jsonl."""
    load_dotenv()
    questions = _load_questions(questions_path, split)
    results_dir.mkdir(parents=True, exist_ok=True)
    cache_path = results_dir / "cache.jsonl"
    out_path = results_dir / f"{split}-{system}.jsonl"
    cache = _load_cache(cache_path)

    api_key = os.getenv("GEMINI_API_KEY")
    model_name = os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    client = genai.Client(api_key=api_key) if api_key else None

    records: list[dict[str, Any]] = []
    with cache_path.open("a", encoding="utf-8") as cache_f:
        for q in questions:
            qid = str(q["id"])
            key = (system, config_version, qid)
            if key in cache:
                records.append(cache[key])
                continue

            top_score: float | None = None
            if system == "baseline":
                if client is None:
                    raise GeminiCallError("GEMINI_API_KEY is not set")
                resp = _with_backoff(lambda: _run_baseline(q["question"], client, model_name))
            elif system == "rag-dense":

                def _dense_ret(text: str) -> tuple[list[Any], float | None]:
                    matched = match_drugs(text)
                    return retrieve(text, matched_drugs=matched)

                resp = _with_backoff(
                    lambda: answer(q["question"], client=client, retriever=_dense_ret)
                )
            else:
                captured_score: list[float | None] = [None]

                def _hybrid_ret(text: str) -> tuple[list[Any], float | None]:
                    matched = match_drugs(text)
                    chunks, score = retrieve(text, matched_drugs=matched, mode="hybrid")
                    captured_score[0] = score
                    return chunks, score

                resp = _with_backoff(
                    lambda: answer(q["question"], client=client, retriever=_hybrid_ret)
                )
                top_score = captured_score[0]

            rec = {
                "question_id": qid,
                "split": split,
                "category": q.get("category", ""),
                "system": system,
                "config_version": config_version,
                "top_rerank_score": top_score,
                "response": resp.model_dump(),
            }
            cache_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            cache_f.flush()
            cache[key] = rec
            records.append(rec)

    with out_path.open("w", encoding="utf-8") as out_f:
        for rec in records:
            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return out_path


def main() -> int:
    """CLI entry point for eval.run."""
    parser = argparse.ArgumentParser(description="Run evaluation split for a system.")
    parser.add_argument("--system", choices=["rag-dense", "rag-hybrid", "baseline"], required=True)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()
    out = run_eval(args.system, args.split)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
