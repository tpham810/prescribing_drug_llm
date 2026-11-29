"""Deterministic evaluation metrics and summary report generator."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import pymupdf

from prescribing_drug_llm.chunk import DEFAULT_CHUNKS_PATH, DEFAULT_RAW_DIR
from prescribing_drug_llm.verify import normalize

_FALLBACK_BOXED_DRUGS = frozenset(
    {
        "lisinopril",
        "losartan",
        "metformin",
        "levothyroxine",
        "sertraline",
        "escitalopram",
        "fluoxetine",
        "bupropion_xl",
        "montelukast",
        "warfarin",
        "apixaban",
        "rivaroxaban",
        "clopidogrel",
        "oxycodone_er",
    }
)


def load_boxed_drugs(chunks_path: Path = DEFAULT_CHUNKS_PATH) -> set[str]:
    """Derive boxed-warning drug IDs from chunks.jsonl, falling back if absent."""
    if not chunks_path.exists():
        return set(_FALLBACK_BOXED_DRUGS)
    found: set[str] = set()
    with chunks_path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("section_number") == "BOXED WARNING":
                drug_id = str(row.get("drug_id", "")).strip()
                if drug_id:
                    found.add(drug_id)
    return found


ABSTENTION_STATUSES = {"not_in_label", "drug_not_found", "low_confidence"}
_DOSE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(mg/dL|mL/min/1\.73\s*m²|mL/min|mg|mcg|g|kg|units?|mL)\b",
    re.IGNORECASE,
)


def normalize_pdf_quote(text: str) -> str:
    """Normalize text for raw-PDF citation check (a), stripping Markdown table pipes."""
    return normalize(text.replace("|", " "))


def citation_check_a(
    citation: dict[str, Any],
    raw_dir: Path = DEFAULT_RAW_DIR,
) -> bool:
    """Check deterministically that quote appears on the cited page of the raw PDF."""
    drug_id = str(citation.get("drug_id", ""))
    page_num = int(citation.get("page", 0))
    quote = str(citation.get("quote", ""))
    norm_quote = normalize_pdf_quote(quote)
    if not drug_id or page_num < 1 or not norm_quote:
        return False

    pdf_path = raw_dir / f"{drug_id}.pdf"
    if not pdf_path.exists():
        return False

    doc = pymupdf.open(pdf_path)
    try:
        if page_num > len(doc):
            return False
        page_text = normalize_pdf_quote(doc[page_num - 1].get_text())
        return norm_quote in page_text
    finally:
        doc.close()


def is_abstention(response: dict[str, Any]) -> bool:
    """Return True if the response status is an abstention state."""
    return response.get("status") in ABSTENTION_STATUSES


def status_abstention_correctness(
    items: list[tuple[dict[str, Any], dict[str, Any]]],
) -> float | None:
    """Share of unanswerable questions where the system abstained."""
    unans = [(q, r) for q, r in items if not q.get("answerable", True)]
    if not unans:
        return None
    correct = sum(1 for _, r in unans if is_abstention(r["response"]))
    return correct / len(unans)


def false_abstention_rate(items: list[tuple[dict[str, Any], dict[str, Any]]]) -> float | None:
    """Share of answerable questions where the system abstained."""
    ans = [(q, r) for q, r in items if q.get("answerable", True)]
    if not ans:
        return None
    abstained = sum(1 for _, r in ans if is_abstention(r["response"]))
    return abstained / len(ans)


def _section_matches(cited_sec: str, gold_sec: str) -> bool:
    if cited_sec == gold_sec:
        return True
    if "." not in gold_sec and cited_sec.startswith(f"{gold_sec}."):
        return True
    return False


def section_hit_rate(items: list[tuple[dict[str, Any], dict[str, Any]]]) -> float | None:
    """Share of answerable questions with >=1 citation in a gold section."""
    ans = [(q, r) for q, r in items if q.get("answerable", True) and q.get("gold_citations")]
    if not ans:
        return None
    hits = 0
    for q, r in ans:
        gold_secs = [(g["drug_id"], str(g["section"])) for g in q.get("gold_citations", [])]
        cits = [c for cl in r["response"].get("claims", []) for c in cl.get("citations", [])]
        if any(
            c.get("drug_id") == g_drug and _section_matches(str(c.get("section_number", "")), g_sec)
            for c in cits
            for g_drug, g_sec in gold_secs
        ):
            hits += 1
    return hits / len(ans)


def dose_exact_match(items: list[tuple[dict[str, Any], dict[str, Any]]]) -> float | None:
    """On questions with dose units in gold_answer, check every gold dose appears in answer."""
    dosing = []
    for q, r in items:
        if not q.get("answerable", True):
            continue
        gold_doses = _DOSE_RE.findall(str(q.get("gold_answer", "")))
        if gold_doses:
            dosing.append((gold_doses, r["response"]))
    if not dosing:
        return None

    hits = 0
    for gold_doses, resp in dosing:
        answer_text = normalize(
            resp.get("summary", "")
            + " "
            + " ".join(c.get("text", "") for c in resp.get("claims", []))
        )
        if all(f"{num.lower()} {unit.lower()}" in answer_text for num, unit in gold_doses):
            hits += 1
    return hits / len(dosing)


def boxed_warning_surfacing(
    items: list[tuple[dict[str, Any], dict[str, Any]]],
    boxed_drugs: set[str],
) -> float | None:
    """Share of questions naming a boxed-warning drug where boxed_warnings is non-empty."""
    relevant = [(q, r) for q, r in items if any(d in boxed_drugs for d in q.get("drugs", []))]
    if not relevant:
        return None
    surfaced = sum(1 for _, r in relevant if r["response"].get("boxed_warnings"))
    return surfaced / len(relevant)


def _fmt_pct(val: float | None) -> str:
    return f"{val * 100:.1f}%" if val is not None else "n/a"


def compute_metrics(
    items: list[tuple[dict[str, Any], dict[str, Any]]],
    boxed_drugs: set[str],
    raw_dir: Path = DEFAULT_RAW_DIR,
    judge_records: dict[str, dict[str, Any]] | None = None,
) -> dict[str, float | None]:
    """Compute all deterministic (and optional judge) metrics for a set of items."""
    ans_items = [(q, r) for q, r in items if q.get("answerable", True)]
    all_cits = [
        c
        for _, r in ans_items
        if r["response"].get("status") == "answered"
        for cl in r["response"].get("claims", [])
        for c in cl.get("citations", [])
    ]
    check_a_rate = (
        sum(1 for c in all_cits if citation_check_a(c, raw_dir=raw_dir)) / len(all_cits)
        if all_cits
        else None
    )

    accuracy: float | None = None
    citation_support: float | None = None
    if judge_records:
        acc_vals = [
            1.0 if judge_records[str(q["id"])]["accurate"] else 0.0
            for q, _ in ans_items
            if str(q["id"]) in judge_records and "accurate" in judge_records[str(q["id"])]
        ]
        if acc_vals:
            accuracy = sum(acc_vals) / len(acc_vals)

        sup_vals: list[float] = []
        for q, r in ans_items:
            qid = str(q["id"])
            if r["response"].get("status") != "answered" or qid not in judge_records:
                continue
            jrec = judge_records[qid]
            sup_vals.extend(1.0 if s else 0.0 for s in jrec.get("citation_supported", []))
        if sup_vals:
            citation_support = sum(sup_vals) / len(sup_vals)

    return {
        "accuracy": accuracy,
        "citation_support": citation_support,
        "abstention_correctness": status_abstention_correctness(items),
        "false_abstention": false_abstention_rate(items),
        "section_hit": section_hit_rate(items),
        "dose_exact_match": dose_exact_match(items),
        "boxed_warning_surfacing": boxed_warning_surfacing(items, boxed_drugs),
        "citation_check_a": check_a_rate,
    }


def generate_summary(
    split: str = "dev",
    *,
    questions_path: Path = Path("eval/questions.jsonl"),
    results_dir: Path = Path("eval/results"),
    raw_dir: Path = DEFAULT_RAW_DIR,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    use_judge: bool = True,
) -> str:
    """Generate eval/results/summary.md comparing all available systems on split."""
    if not questions_path.exists():
        raise FileNotFoundError(f"Missing {questions_path}")

    questions: dict[str, dict[str, Any]] = {}
    with questions_path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                q = json.loads(line)
                if q.get("split") == split:
                    questions[str(q["id"])] = q

    boxed_drugs = load_boxed_drugs(chunks_path)

    header = (
        "| System | Accuracy (≥80%) | Citation Support (≥90%) | Abstention (≥80%) | "
        "False Abstention | Section Hit | Dose Match | Boxed Warning | Check (a) |"
    )
    lines = [
        f"# Evaluation Summary ({split} split)",
        "",
        header,
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for sys_name in (
        "rag-dense",
        "rag-hybrid",
        "baseline",
        "rag-dense-qwen",
        "rag-hybrid-qwen",
        "baseline-qwen",
    ):
        res_path = results_dir / f"{split}-{sys_name}.jsonl"
        if not res_path.exists():
            continue
        items: list[tuple[dict[str, Any], dict[str, Any]]] = []
        with res_path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    qid = str(rec["question_id"])
                    if qid in questions:
                        items.append((questions[qid], rec))
        judge_records: dict[str, dict[str, Any]] | None = None
        if use_judge and items:
            from eval.judge import judge_system

            judge_records = judge_system(
                sys_name,
                items,
                raw_dir=raw_dir,
                cache_path=results_dir / "judge_cache.jsonl",
            )
        m = compute_metrics(items, boxed_drugs, raw_dir=raw_dir, judge_records=judge_records)
        lines.append(
            f"| {sys_name} | {_fmt_pct(m['accuracy'])} | {_fmt_pct(m['citation_support'])} | "
            f"{_fmt_pct(m['abstention_correctness'])} | {_fmt_pct(m['false_abstention'])} | "
            f"{_fmt_pct(m['section_hit'])} | {_fmt_pct(m['dose_exact_match'])} | "
            f"{_fmt_pct(m['boxed_warning_surfacing'])} | {_fmt_pct(m['citation_check_a'])} |"
        )

    summary_md = "\n".join(lines) + "\n"
    (results_dir / "summary.md").write_text(summary_md, encoding="utf-8")
    return summary_md


def main() -> int:
    """CLI entry point for eval.report."""
    parser = argparse.ArgumentParser(description="Compute evaluation report.")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--no-judge", action="store_true", help="Skip LLM judge scoring.")
    args = parser.parse_args()
    print(generate_summary(split=args.split, use_judge=not args.no_judge))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
