# Implementation Plan: Prescribing Drug LLM — V1

Source spec: `SPEC.md`
Task details: `tasks/todo.md`
Window: 2026-11-30 → 2026-12-13 (14 days, the last day is buffer)

## Overview

This plan builds the label-grounded RAG app described in `SPEC.md`. The pipeline runs from FDA PDFs through section-aware chunks, ChromaDB plus BM25 hybrid retrieval and Gemini structured answers to a deterministic quote check, served by FastAPI to a React UI. An evaluation harness scores accuracy, citation support and abstention against a plain-Gemini baseline.

The order puts risk first: packaging, dependency installs, Gemini API/schema smoke check, PDF section parsing, and the 5-label parser check (`T14`) come before downstream indexing and evaluation. After that, a **thin end-to-end slice** (dense retrieval only, minimal UI) goes in, and the eval harness follows it. Retrieval upgrades (BM25, reranker, threshold) are then measured on the dev split, not guessed.

## Dependency Graph

```
T1 scaffold + deps + Gemini/Node smoke check
 └─ T2 drugs.csv (pinned revisions + aliases) + download ──┐
     └─ T3 section parser (TOC-checked + post-17 stop)     ├─ T9 gold question set (human, parallel)
         └─ T4 tables + chunker                            │
             └─ T14 parser check (Phase 1 gate) ───────────┼──────────────────────────────────┐
                 └─ T5 Chroma index + dense retrieval      │                                  │
                     └─ T6 answer pipeline (generate + verify + boxed warning)                │
                         └─ T7 FastAPI endpoints           │                                  │
                             └─ T8 minimal React UI ── Checkpoint B (thin slice demo)         │
                                 └─ T13 UI completion      │                                  │
                         └─ T10 eval harness ◄─────────────┘                                  │
                             └─ T11 LLM judge                                                 │
                                 └─ T12 hybrid retrieval + offline threshold (tuned on dev)   │
                                     └─ Checkpoint C (dev dense vs hybrid)                    │
                                         └─ T15 final test run + human grading                │
                                             └─ T16 README ◄─ T13, T14 ── Checkpoint D (complete)
```

## Architecture Decisions

- **The thin slice comes before quality work.** T5–T8 ship with dense-only retrieval, so a demoable path exists by about Dec 6. BM25, the reranker and the threshold (T12) come after the harness (T10–T11) can measure them.
- **The answer pipeline lives in `generate.py` with injectable dependencies.** `answer(question, *, client=None, retriever=None) -> AskResponse` takes an injectable Gemini `client` and `retriever` (returning `(chunks, top_score | None)` and defaulting to lazy-loaded app singletons for CLI use), so unit/integration tests and dense-vs-hybrid eval runs never share mutable global state. `api.py` stays thin.
- **Explicit status and failure boundaries.** `generate.py` strips any non-empty `summary`/`claims` if Gemini returns `not_in_label`; catches Gemini timeouts, 429s, or schema failures to return a clean error rather than an unhandled 500; and rejects >2 matched in-corpus drugs with a clear message. (Accepted trade-off: under `SPEC.md`'s dictionary-only lookup with no NER model, an unrecognized drug in a mixed pair like `"clopidogrel with ibuprofen"` is not detected.)
- **The gold set is human-written, in parallel and early.** The author writes `eval/questions.jsonl` from the PDFs (T9) while the code is being built. It's committed before any test-split run, and Checkpoint B demos use a dev/non-test question so test-split answers aren't seen beforehand.
- **Section detection is a regex over PyMuPDF text spans**, using font size or bold as a tiebreaker. Real PLR labels head boxed warnings as `WARNING: <TITLE>` (stored with canonical `section_number = "BOXED WARNING"`), omit inapplicable sections (e.g., 9, 15) while preserving numbering, and append Medication Guides / IFUs after Section 17. Coverage is checked against each label's TOC, and parsing stops before post-17 appendices.
- **Citation page resolution and eval check (a).** For multi-page chunks (`page_start`..`page_end`), `citation.page` is resolved to the specific page containing the quote, and eval check (a) normalizes Markdown table delimiters (`|`) when matching table quotes against raw PDF text.
- **Explicit `--system` naming (`rag-dense`, `rag-hybrid`, `baseline`).** Deviates from `SPEC.md`'s single `--system rag` so dense-only and hybrid runs never overwrite each other in `eval/results/{split}-{system}.jsonl`.

## Task List

### Phase 1 — Foundation and parsing (Nov 30 – Dec 2)
- [ ] T1: Scaffold project (`[build-system]`, `pytest` `pythonpath`, `.gitignore` for `data/raw/`, `data/processed/`, `data/index/`, `.env`, `web/node_modules/`, `web/dist/` keeping `data/drugs.csv` tracked, `.editorconfig` fixes, `node`/`npm` check), verify deps on 3.14 (CPU `torch`, `python-dotenv`, `httpx` — Ask-first for non-SPEC deps), pre-cache BGE, and run Gemini API/model/schema smoke check
- [ ] T2: Build `drugs.csv` (28 PLR labels, display-cased + lowercased match keys, alias policy, pinned PDF SHA-256/revision date; Ask-first if an innovator like Coumadin is unavailable) and the `download` command
- [ ] T3: Section parser with page tracking, `WARNING:` boxed-warning detection (`section_number = "BOXED WARNING"`), post-17 stop rule, and per-label TOC coverage check
- [ ] T4: Table extraction and chunker → `chunks.jsonl`
- [ ] T14: Parser comparison on 5 labels → `eval/results/parser_check.md` (half-day timebox before `T5` indexing)

### Checkpoint A — all 28 labels parse
- [ ] `pytest` and `ruff` pass
- [ ] Every label's detected sections match its own TOC (plus Boxed Warning where present), or gaps are explicitly listed
- [ ] `T14` (`eval/results/parser_check.md`) confirms the text/table split on 5 labels, and `T4` spot-checks 3 table chunks against the PDF

### Phase 2 — Thin end-to-end slice (Dec 3 – Dec 6)
- [ ] T5: Chroma index and drug-filtered dense retrieval (with isolated `EphemeralClient` collections in tests)
- [ ] T6: Answer pipeline: Gemini structured output, quote verification, boxed warnings, `answered | not_in_label | drug_not_found` (leaving `low_confidence` to T12)
- [ ] T7: FastAPI endpoints `/api/ask`, `/api/drugs`, page PNG
- [ ] T8: Minimal React UI: ask, answer, citation chips, disclaimer
- [ ] T9: Gold question set, 10 dev + 45 test (human; starts after T2 on Dec 2, done by Dec 6); `test_questions.py` skips PDF-only page checks when `data/raw/` is absent

### Checkpoint B — demo the thin slice (review with human)
- [ ] Ask a non-test-split question (e.g., from dev or ad-hoc) in the browser and get a cited answer
- [ ] An unknown drug returns `drug_not_found` (boxed-warning UI callout is verified in T13)
- [ ] `questions.jsonl` is committed with 55 validated entries

### Phase 3 — Measure, then improve retrieval (Dec 7 – Dec 9)
- [ ] T10: Eval harness: run `--system rag-dense|baseline` (and `rag-hybrid` once T12 lands), record `top_rerank_score` (nullable before T12), cache in `eval/results/cache.jsonl` by `(system, config_version, question_id)`, and compute deterministic metrics
- [ ] T11: LLM judge for accuracy and citation entailment (cached in `eval/results/judge_cache.jsonl` by `(judge_version, system, question_id)`)
- [ ] T12: Hybrid retrieval (BM25 + RRF + section boost + reranker) + `generate.py` `low_confidence` threshold tuned offline on dev (`--system rag-hybrid`)

### Checkpoint C — dev split numbers
- [ ] `eval.report` prints dev metrics for `rag-dense` vs `rag-hybrid` vs `baseline`
- [ ] Hybrid is compared against dense-only on dev accuracy and citation support (noting 10-question dev variance)
- [ ] Review with human: whether the targets look reachable, and what to fix

### Phase 4 — Finish and final evaluation (Dec 10 – Dec 12)
- [ ] T13: UI completion (depends on T8): boxed-warning callout, page viewer, flags, footer, states, a11y
- [ ] T15: Final test-split run (depends on T12, T9): `rag-hybrid` (`test-rag-hybrid.jsonl`) plus `baseline` (`test-baseline.jsonl`), human grading of 9 questions, commit results
- [ ] T16: README (depends on T13, T14, T15) with setup, commands, disclaimer and results (verify fresh-clone `pytest` passes before `download`)

### Checkpoint D — complete
- [ ] Every Success Criterion in `SPEC.md` (including `T14` `eval/results/parser_check.md`) is met, or any miss is reported honestly in the README
- [ ] Buffer day: Dec 13

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| `chromadb` / `torch` / `pdfplumber` have no Python 3.14 wheels | High | T1 checks this first; 3.12 fallback updates both `.python-version` and `pyproject.toml` (`requires-python`) |
| Section headings vary between labels (case, bold, two-column Highlights, wrapped titles, `WARNING:` boxed warnings, omitted sections, post-17 guides) | High | T3 checks against each label's TOC, stops after Section 17, and T14 validates 5 labels before indexing |
| Garbled table extraction (merged cells, footnotes) or check (a) false failures on Markdown `\|` | High: wrong doses / skewed metric | Tables become their own chunks, T14 checks them by hand, check (a) normalizes table pipes, and the page viewer lets users confirm |
| A label is non-PLR or discontinued on DailyMed (e.g., Coumadin) | Med | T2 checks PLR format and availability at download time and pins revision hashes; swapping a drug is Ask-first |
| Gemini model/schema incompatibility or daily quota caps during eval (~300 calls/run) | Med | T1 runs a live `GEMINI_MODEL` + schema smoke check; `eval/run.py` and `eval/judge.py` both cache with versioned keys and retry 429s with backoff |
| Writing the gold set takes longer than planned (55 questions) | Med | T9 starts Dec 2 after T2 downloads, in parallel with T3–T8; the 13 sample questions in `SPEC.md` are a format reference |
| Model downloads are large (BGE base ~440 MB, reranker ~1.1 GB, CUDA `torch` multi-GB on Linux) | Low | Configure CPU-only `torch` and pre-cache BGE in T1, reranker in T12 |
| Small dev/human-grading sample sizes (10 dev / 9 human) make thresholds noisy | Med | Accepted 14-day scope trade-off from `SPEC.md`; document variance rather than gating on 10-question noise |
| The 80/90/80 targets are missed | Med | Checkpoint C shows the gap early; if a target is still missed at T15, it's reported honestly rather than tuned on the test split |
