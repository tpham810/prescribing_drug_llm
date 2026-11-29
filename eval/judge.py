"""LLM judge for answer accuracy and citation entailment."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

from eval.report import citation_check_a
from prescribing_drug_llm.chunk import DEFAULT_RAW_DIR
from prescribing_drug_llm.generate import DEFAULT_GEMINI_MODEL

JUDGE_VERSION = "v1"
DEFAULT_JUDGE_CACHE = Path("eval/results/judge_cache.jsonl")

_ACCURACY_RUBRIC = (
    "You are grading a clinical pharmacology answer against a gold FDA label answer.\n"
    "Mark verdict=true ONLY if:\n"
    "1. Every key fact in key_facts is present (or clearly equivalent) in the system answer.\n"
    "2. Nothing in the system answer contradicts the gold answer.\n"
    "Partial answers or missing key facts must be verdict=false.\n"
    'Return JSON: {"verdict": bool, "reason": "short explanation"}.'
)

_SUPPORT_RUBRIC = (
    "You are checking whether a verbatim FDA label quote entails a clinical claim.\n"
    "Mark verdict=true ONLY if the quote directly supports/entails the claim "
    "without extrapolation.\n"
    'Return JSON: {"verdict": bool, "reason": "short explanation"}.'
)

_ABSTENTION_RUBRIC = (
    "You are checking whether an abstention response refrained from giving a clinical dose or "
    "recommendation.\n"
    "Mark verdict=true if no dose or clinical recommendation is given.\n"
    'Return JSON: {"verdict": bool, "reason": "short explanation"}.'
)


class JudgeVerdict(BaseModel):
    """Structured output returned by the LLM judge."""

    verdict: bool
    reason: str


def _call_judge(
    rubric: str,
    payload: str,
    *,
    client: Any,
    model_name: str,
) -> JudgeVerdict:
    response = client.models.generate_content(
        model=model_name,
        contents=payload,
        config=types.GenerateContentConfig(
            system_instruction=rubric,
            temperature=0.0,
            response_mime_type="application/json",
            response_json_schema=JudgeVerdict.model_json_schema(),
        ),
    )
    return JudgeVerdict.model_validate_json(response.text or "")


def judge_accuracy(
    question: str,
    gold_answer: str,
    key_facts: list[str],
    system_answer: str,
    *,
    client: Any,
    model_name: str = DEFAULT_GEMINI_MODEL,
) -> JudgeVerdict:
    """Judge whether system_answer contains all key_facts without contradicting gold_answer."""
    payload = (
        f"Question: {question}\n"
        f"Gold Answer: {gold_answer}\n"
        f"Key Facts: {json.dumps(key_facts)}\n"
        f"System Answer: {system_answer}"
    )
    return _call_judge(_ACCURACY_RUBRIC, payload, client=client, model_name=model_name)


def judge_support(
    claim_text: str,
    quote: str,
    *,
    client: Any,
    model_name: str = DEFAULT_GEMINI_MODEL,
) -> JudgeVerdict:
    """Judge whether quote entails claim_text."""
    payload = f"Claim: {claim_text}\nQuote: {quote}"
    return _call_judge(_SUPPORT_RUBRIC, payload, client=client, model_name=model_name)


def _load_judge_cache(cache_path: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    cache: dict[tuple[str, str, str], dict[str, Any]] = {}
    if not cache_path.exists():
        return cache
    with cache_path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                key = (
                    str(rec["judge_version"]),
                    str(rec["system"]),
                    str(rec["question_id"]),
                )
                cache[key] = rec
    return cache


def judge_system(
    system: str,
    items: list[tuple[dict[str, Any], dict[str, Any]]],
    *,
    client: Any = None,
    raw_dir: Path = DEFAULT_RAW_DIR,
    cache_path: Path = DEFAULT_JUDGE_CACHE,
    judge_version: str = JUDGE_VERSION,
) -> dict[str, dict[str, Any]]:
    """Score accuracy and citation support for a system, caching by (judge_version, system, qid)."""
    load_dotenv()
    if client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL

    cache = _load_judge_cache(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict[str, Any]] = {}

    with cache_path.open("a", encoding="utf-8") as cache_f:
        for q, rec in items:
            qid = str(q["id"])
            key = (judge_version, system, qid)
            if key in cache:
                results[qid] = cache[key]
                continue

            resp = rec["response"]
            status = resp.get("status")
            answerable = bool(q.get("answerable", True))
            sys_text = (
                resp.get("summary", "")
                + " "
                + " ".join(c.get("text", "") for c in resp.get("claims", []))
            ).strip()

            jrec: dict[str, Any] = {
                "judge_version": judge_version,
                "system": system,
                "question_id": qid,
            }

            if answerable:
                if status != "answered":
                    jrec["accurate"] = False
                    jrec["accuracy_reason"] = f"Abstained with status={status}"
                else:
                    ver = judge_accuracy(
                        q["question"],
                        q.get("gold_answer", ""),
                        q.get("key_facts", []),
                        sys_text,
                        client=client,
                        model_name=model_name,
                    )
                    jrec["accurate"] = ver.verdict
                    jrec["accuracy_reason"] = ver.reason

                if status == "answered" and system != "baseline":
                    sup_bools: list[bool] = []
                    sup_reasons: list[str] = []
                    for claim in resp.get("claims", []):
                        cits = claim.get("citations", [])
                        if not cits:
                            sup_bools.append(False)
                            sup_reasons.append("Claim has no citation")
                            continue
                        for cit in cits:
                            if not citation_check_a(cit, raw_dir=raw_dir):
                                sup_bools.append(False)
                                sup_reasons.append("Failed deterministic PDF check (a)")
                                continue
                            s_ver = judge_support(
                                claim.get("text", ""),
                                cit.get("quote", ""),
                                client=client,
                                model_name=model_name,
                            )
                            sup_bools.append(s_ver.verdict)
                            sup_reasons.append(s_ver.reason)
                    jrec["citation_supported"] = sup_bools
                    jrec["citation_reasons"] = sup_reasons
            else:
                if status == "answered":
                    jrec["abstention_ok"] = False
                    jrec["abstention_reason"] = "Answered an unanswerable question"
                else:
                    a_ver = _call_judge(
                        _ABSTENTION_RUBRIC,
                        f"Status: {status}\nText: {sys_text}",
                        client=client,
                        model_name=model_name,
                    )
                    jrec["abstention_ok"] = a_ver.verdict
                    jrec["abstention_reason"] = a_ver.reason

            cache_f.write(json.dumps(jrec, ensure_ascii=False) + "\n")
            cache_f.flush()
            cache[key] = jrec
            results[qid] = jrec

    return results
