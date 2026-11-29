"""Unit tests for the LLM judge rubrics and caching."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from eval.judge import JudgeVerdict, judge_accuracy, judge_support, judge_system


class _RuleBasedJudgeModels:
    """Deterministic stub simulating Gemini judge verdicts on the 4 hand-made cases."""

    def generate_content(self, **kwargs: object) -> SimpleNamespace:
        contents = str(kwargs.get("contents", ""))
        if "missing key fact" in contents.lower():
            v = JudgeVerdict(verdict=False, reason="Missing required key fact")
        elif "40 mg" in contents.lower():
            v = JudgeVerdict(verdict=False, reason="Contradicts gold answer")
        elif "unrelated quote" in contents.lower():
            v = JudgeVerdict(verdict=False, reason="Quote does not entail claim")
        else:
            v = JudgeVerdict(verdict=True, reason="All key facts present and entailed")
        return SimpleNamespace(text=v.model_dump_json())


class _StubJudgeClient:
    def __init__(self) -> None:
        self.models = _RuleBasedJudgeModels()


def test_judge_four_hand_made_cases() -> None:
    """Judge handles correct, missing key fact, contradicted, and unrelated quote cases."""
    client = _StubJudgeClient()

    ok = judge_accuracy(
        "apixaban dose?",
        "5 mg twice daily",
        ["5 mg", "twice daily"],
        "The dose is 5 mg twice daily.",
        client=client,
    )
    assert ok.verdict is True

    missing = judge_accuracy(
        "apixaban dose?",
        "5 mg twice daily",
        ["5 mg", "twice daily"],
        "Missing key fact: take twice daily.",
        client=client,
    )
    assert missing.verdict is False

    contra = judge_accuracy(
        "simvastatin max dose with amlodipine?",
        "Do not exceed 20 mg daily",
        ["20 mg"],
        "Take 40 mg daily.",
        client=client,
    )
    assert contra.verdict is False

    unrelated = judge_support(
        "Recommended dose is 5 mg twice daily.",
        "Unrelated quote: store at room temperature.",
        client=client,
    )
    assert unrelated.verdict is False


def test_judge_system_caches_and_counts_uncited_claim_as_unsupported(tmp_path: Path) -> None:
    """Claims without citations count as unsupported and results are cached."""
    client = _StubJudgeClient()
    cache_path = tmp_path / "judge_cache.jsonl"
    items = [
        (
            {
                "id": "q1",
                "answerable": True,
                "question": "apixaban dose?",
                "gold_answer": "5 mg twice daily",
                "key_facts": ["5 mg", "twice daily"],
            },
            {
                "response": {
                    "status": "answered",
                    "summary": "5 mg twice daily.",
                    "claims": [{"text": "5 mg twice daily.", "citations": []}],
                }
            },
        )
    ]

    res1 = judge_system("rag-dense", items, client=client, cache_path=cache_path)
    assert res1["q1"]["accurate"] is True
    assert res1["q1"]["citation_supported"] == [False]
    assert cache_path.exists()

    # Second call reads from cache even if client is None
    res2 = judge_system("rag-dense", items, client=client, cache_path=cache_path)
    assert res2 == res1
