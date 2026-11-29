# Tasks: Prescribing Drug LLM — V1

Spec: `SPEC.md` · Plan: `tasks/plan.md`
Definition of Done for every task: tests pass (`uv run pytest`), lint is clean (`uv run ruff check . && uv run ruff format --check .`, and `npm run build && npm run lint` for `web/`), and the behavior is checked by hand where noted.

---

## Phase 1 — Foundation and parsing

### - [x] T1: Scaffold the project and verify dependencies install

**Description:** Add the dependencies from SPEC Tech Stack (plus `python-dotenv` and `httpx` — Ask-first for non-SPEC deps) to `pyproject.toml` with a `[build-system]` (src layout, `uv`) and `[tool.pytest.ini_options] pythonpath = ["."]`, configure CPU-only `torch`, set up ruff and pytest, fix `.editorconfig` (`insert_final_newline = true` for Python, 2-space indent for `web/`), extend `.gitignore` with `data/raw/`, `data/processed/`, `data/index/`, `.env`, `web/node_modules/`, and `web/dist/` (keeping `data/drugs.csv` tracked), and add `.env.example`. Verify `node`/`npm` availability. Prove that the risky packages import on Python 3.14 and run a live `GEMINI_API_KEY` / `GEMINI_MODEL` / `response_json_schema` smoke check. If any package lacks 3.14 wheels, switch both `.python-version` and `pyproject.toml` (`requires-python`) to 3.12 (pre-approved) and note it in SPEC.

**Acceptance criteria:**
- [ ] `uv sync` succeeds, and `import chromadb, sentence_transformers, pymupdf, pdfplumber, rank_bm25, google.genai, fastapi` works
- [ ] `BAAI/bge-base-en-v1.5` loads and embeds one string (768 dimensions)
- [ ] `uv run pytest` runs (one placeholder test passes) and `ruff check` is clean

**Verification:** `uv run python -c "…imports…; SentenceTransformer('BAAI/bge-base-en-v1.5').encode('x').shape"` → `(768,)`
**Dependencies:** none
**Files:** `pyproject.toml`, `.gitignore`, `.env.example`, `src/prescribing_drug_llm/__init__.py`, `tests/test_smoke.py`
**Scope:** S

### - [x] T2: `drugs.csv` and the download command

**Description:** Fill in `data/drugs.csv` for the 28 drugs in SPEC Corpus, using the innovator label from DailyMed: setid, PDF URL, manufacturer, revision date, SHA-256/pin, `high_risk`, display-cased names, and lowercased match keys/aliases (Ask-first if an innovator like Coumadin is unavailable). `download.py` fetches missing PDFs into `data/raw/{drug_id}.pdf`. Re-running it is idempotent, and a failed download returns a non-zero exit.

**Acceptance criteria:**
- [ ] 28 rows, all columns filled, `drug_id` unique, and generic and brand names lowercased and split with `|`
- [ ] `download` fetches all 28, and a second run downloads nothing
- [ ] Each PDF is checked by hand as PLR format (it has "HIGHLIGHTS OF PRESCRIBING INFORMATION" and numbered sections). A non-PLR label is flagged to the user (Ask first).

**Verification:** `uv run python -m prescribing_drug_llm.download && ls data/raw | wc -l` → 28
**Dependencies:** T1
**Files:** `data/drugs.csv`, `src/prescribing_drug_llm/download.py`
**Scope:** S

### - [x] T3: Section parser with page tracking

**Description:** In `parse.py`, extract text page by page with PyMuPDF and split it into sections and subsections (`WARNING:` boxed warning stored with canonical `section_number = "BOXED WARNING"`, `H` Highlights, `1`…`17`, `2.1`, …), stopping before post-Section-17 appendices (Medication Guide / IFU). Each section records its page range. Commit one real label (apixaban) as a fixture, along with the list of sections expected in it.

**Acceptance criteria:**
- [ ] The fixture parses to exactly the expected section list, and each section has the correct start page
- [ ] Highlights and the Table of Contents are not mistaken for body sections
- [ ] A coverage report (`parse.report()`) checks detected sections against each label's own TOC (handling omitted sections like 9 or 15)

**Verification:** `uv run pytest tests/test_parse.py`; the coverage report over all 28 labels matches each label's TOC (fix or note any gaps at Checkpoint A)
**Dependencies:** T2
**Files:** `src/prescribing_drug_llm/parse.py`, `tests/test_parse.py`, `tests/fixtures/apixaban.pdf`, `tests/fixtures/apixaban_sections.json`
**Scope:** M

### - [x] T4: Table extraction and chunker

**Description:** Extract tables with pdfplumber on each page, serialize them to Markdown, and assign them to the section that contains them. `chunk.py` splits sections into chunks of about 400 tokens with about 15% overlap inside a section, keeps each table as one chunk, and writes `data/processed/chunks.jsonl` with the metadata listed in SPEC.

**Acceptance criteria:**
- [ ] No chunk crosses a section boundary, and table chunks have `is_table=true` and are never split
- [ ] Every chunk has `chunk_id, drug_id, section_number, section_title, page_start, page_end, is_table, label_revision_date`
- [ ] Table text is not duplicated in the surrounding prose chunk

**Verification:** `uv run pytest tests/test_chunk.py`; spot-check 3 table chunks (Eliquis, Xarelto and Glucophage dosing) against the PDF
**Dependencies:** T3
**Files:** `src/prescribing_drug_llm/chunk.py`, `src/prescribing_drug_llm/parse.py`, `tests/test_chunk.py`
**Scope:** M

### - [x] T14: Parser comparison (Phase 1 gate, half-day timebox)

**Description:** For apixaban, rivaroxaban, metformin, simvastatin and insulin glargine, compare PyMuPDF and pdfplumber on (a) section headings detected out of the true count and (b) correct table cells in the renal or dosing tables, checked by hand against the PDF.

**Acceptance criteria:**
- [ ] `eval/results/parser_check.md` has a table per label for each parser, plus a one-paragraph conclusion
- [ ] The conclusion either confirms the current split (PyMuPDF for text, pdfplumber for tables) or names the change

**Verification:** read the write-up before starting `T5`
**Dependencies:** T4
**Files:** `eval/results/parser_check.md`, `eval/parser_check.py`
**Scope:** S

### Checkpoint A — all 28 labels parse
- [x] All tests pass and ruff is clean
- [x] The coverage report matches each label's TOC (plus Boxed Warning where one exists), or gaps are listed
- [x] `T14` confirms the text/table split on 5 labels before downstream indexing

---

## Phase 2 — Thin end-to-end slice

### - [x] T5: Chroma index and drug-filtered dense retrieval

**Description:** `build_index.py` runs parse → chunk → BGE embeddings and recreates the Chroma `labels` collection (cosine distance, our embeddings, full metadata). In `retrieve.py`, `match_drugs(question)` does dictionary matching with word boundaries, and `retrieve(question)` runs a Chroma query filtered by `where={"drug_id": {"$in": ...}}` and returns the top 8.

**Acceptance criteria:**
- [ ] `match_drugs` handles brand and generic names, any case, two drugs at once, and no match. Matches are on whole words, so "warfarin" is not found inside "warfarinization"
- [ ] Retrieval returns chunks only from the matched drugs
- [ ] Building the index twice leaves the same number of chunks (no duplicates)

**Verification:** `uv run pytest tests/test_retrieve.py` (uses an `EphemeralClient` with a few chunks); `uv run python -m prescribing_drug_llm.build_index` runs on all 28
**Dependencies:** T14
**Files:** `src/prescribing_drug_llm/build_index.py`, `src/prescribing_drug_llm/retrieve.py`, `tests/test_retrieve.py`
**Scope:** M

### - [x] T6: Answer pipeline

**Description:** `models.py` holds the Pydantic `AnswerModel` (the LLM output) and `AskResponse` (the API output). `generate.answer(question, *, client=None, retriever=None)` takes an injectable Gemini `client` and `retriever` (returning `(chunks, top_score | None)`), returning `drug_not_found` without calling the LLM when no drug matches and rejecting >2 matched in-corpus drugs. Otherwise it retrieves, calls Gemini with `response_json_schema` at temperature 0 using the grounded prompt (catching timeouts/429s/invalid JSON cleanly), runs `verify.py` (quote normalization, resolving `citation.page` within `page_start..page_end`, flagging, removing claims with no valid citation, falling back to `not_in_label` and stripping any non-empty `summary`/`claims`), attaches boxed-warning chunks and fills in label metadata.

**Acceptance criteria:**
- [ ] A fabricated quote is flagged, a variant that differs only in whitespace or hyphenation passes, and a claim whose citations all fail is removed
- [ ] A boxed warning is attached whenever a matched drug has one, whatever the LLM returned
- [ ] With a stubbed client and retriever, status transitions match `answered | not_in_label | drug_not_found` (`low_confidence` is added in T12)

**Verification:** `uv run pytest tests/test_verify.py`; one live call: `uv run python -c "from prescribing_drug_llm.generate import answer; print(answer('apixaban dose for AF?'))"` returns a cited answer
**Dependencies:** T5
**Files:** `src/prescribing_drug_llm/models.py`, `src/prescribing_drug_llm/generate.py`, `src/prescribing_drug_llm/verify.py`, `tests/test_verify.py`
**Scope:** M

### - [x] T7: FastAPI endpoints

**Description:** `api.py` exposes `POST /api/ask` (question of 1–500 characters, otherwise 422), `GET /api/drugs` and `GET /api/labels/{drug_id}/pages/{n}` (PNG via PyMuPDF `get_pixmap`, 404 for an unknown drug or a page out of range). Models and the index load once at startup. Questions are not logged.

**Acceptance criteria:**
- [ ] Each endpoint returns the response shape in SPEC, and a bad input returns 422 or 404
- [ ] No question text appears in Uvicorn or app logs (the access log shows only the path)
- [ ] The integration test passes with the fixture index and a stubbed Gemini

**Verification:** `uv run pytest tests/test_api.py`; `curl -s localhost:8000/api/drugs | jq length` → 28
**Dependencies:** T6
**Files:** `src/prescribing_drug_llm/api.py`, `tests/test_api.py`
**Scope:** S

### - [x] T8: Minimal React UI

**Description:** Scaffold `web/` with Vite (React + TS) and proxy `/api` to `:8000`. `api.ts` mirrors `AskResponse` and calls the API. `App.tsx` has a question box, a status badge, the summary, a claims list with citation chips (`Eliquis §2.1 p.3`) that expand to show the quote, and the persistent disclaimer.

**Acceptance criteria:**
- [ ] Asking a question in the browser shows the answer and its citation chips; a chip expands to show the quote
- [ ] The disclaimer is always visible
- [ ] `npm run build && npm run lint` pass

**Verification:** run the API and `npm run dev`, then ask the 3 Checkpoint B questions by hand
**Dependencies:** T7
**Files:** `web/vite.config.ts`, `web/src/api.ts`, `web/src/App.tsx`, `web/src/components/AnswerCard.tsx`, `web/src/components/CitationChip.tsx`
**Scope:** M

### - [ ] T9: Gold question set (human, parallel)

**Description:** The author writes 55 questions (10 dev, 45 test) into `eval/questions.jsonl` using the schema and category counts in SPEC. Each gold answer, key fact and citation comes from the downloaded PDF. A test validates the file.

**Acceptance criteria:**
- [ ] Test split counts by category: 10 / 8 / 7 / 6 / 6 / 8, and dev has 10 covering every category
- [ ] Every answerable entry has non-empty `key_facts` and `gold_citations`, and every page in `gold_citations` exists in that drug's PDF (PDF-only page check skipped via `pytest.mark.skipif` when `data/raw/` is absent)
- [ ] Committed before any test-split run (the git log shows the order)

**Verification:** `uv run pytest tests/test_questions.py`
**Dependencies:** T2 (PDFs). It can run alongside T3–T8.
**Files:** `eval/questions.jsonl`, `tests/test_questions.py`
**Scope:** S (code), plus about 1 day of human work

### Checkpoint B — thin slice demo (review with human)
- [ ] In the browser: a non-test-split question gets a cited answer, and "ibuprofen dose" gets `drug_not_found` (boxed-warning callout is verified in T13)
- [ ] T9 is committed
- [ ] Commit, then review together before moving on to the evaluation work

---

## Phase 3 — Measure, then improve

### - [x] T10: Eval harness with deterministic metrics

**Description:** `eval/run.py --system rag-dense|rag-hybrid|baseline --split dev|test` runs each question, records `top_rerank_score` (nullable before T12), and writes `eval/results/{split}-{system}.jsonl`. It caches in `eval/results/cache.jsonl` by `(system, config_version, question_id)`, so a rerun only redoes failures, and retries on 429 with backoff. The baseline is Gemini with no retrieval, using the SPEC prompt. `eval/report.py` computes status-based abstention, false abstention, section hit rate, dose exact match, boxed-warning surfacing and citation check (a): the quote is found on the cited page of the **raw PDF** (normalizing Markdown table pipes).

**Acceptance criteria:**
- [ ] `rag-dense` and `baseline` run on dev end to end (`rag-hybrid` added in T12), and a rerun makes no new API calls
- [ ] Check (a) reads page text straight from the PDF, not from chunks
- [ ] `summary.md` has an overall table plus a per-category breakdown for each system

**Verification:** `uv run python -m eval.run --system rag-dense --split dev && uv run python -m eval.report`; unit tests for the metric functions on hand-made records
**Dependencies:** T6, T9
**Files:** `eval/run.py`, `eval/report.py`, `tests/test_eval_metrics.py`
**Scope:** M

### - [x] T11: LLM judge

**Description:** `eval/judge.py` holds the rubric prompts, temperature 0, JSON `{verdict, reason}`. The accuracy rubric is: answered, every key fact present, nothing contradicts the label. The support rubric asks whether the quote entails the claim. Wire the judge into `report.py` to produce answer accuracy and citation support as the SPEC defines them (a claim with no citation counts as unsupported). Cache judge results in `eval/results/judge_cache.jsonl` by `(judge_version, system, question_id)`.

**Acceptance criteria:**
- [ ] `report.py` prints accuracy, citation support and abstention correctness against the 80 / 90 / 80 targets
- [ ] The judge is checked on 4 hand-made cases (correct, missing key fact, contradicted, quote unrelated to claim) and gives the expected verdict on each
- [ ] Per-item judge reasons are kept in the results file for human review

**Verification:** `uv run python -m eval.report --split dev` shows all three headline metrics
**Dependencies:** T10
**Files:** `eval/judge.py`, `eval/report.py`
**Scope:** S

### - [x] T12: Hybrid retrieval and confidence threshold

**Description:** Add BM25 (rank-bm25 over `chunks.jsonl`, drug-filtered), reciprocal rank fusion with the dense results, the keyword → section boost, `CrossEncoder('BAAI/bge-reranker-base')` reranking to the top 8 with at least 2 per drug for pair questions, and `low_confidence` when the top rerank score falls below a threshold. Choose the threshold on dev to maximize abstention correctness without raising false abstention.

**Acceptance criteria:**
- [ ] Pair questions return chunks from both labels
- [ ] On dev, hybrid is ≥ dense-only on accuracy and citation support; both runs are kept in `eval/results/`
- [ ] The threshold value is recorded in code, with a one-line comment naming the dev run that chose it

**Verification:** `uv run pytest tests/test_retrieve.py`; `eval.run --split dev` for both `rag-dense` and `rag-hybrid`, and `eval.report` compares them
**Dependencies:** T11
**Files:** `src/prescribing_drug_llm/retrieve.py`, `src/prescribing_drug_llm/build_index.py`, `src/prescribing_drug_llm/generate.py`, `tests/test_retrieve.py`
**Scope:** M

### Checkpoint C — dev numbers (review with human)
- [ ] The dev summary shows dense-only vs hybrid and RAG vs baseline
- [ ] Decide what to fix before the final run if the dev numbers are far below target

---

## Phase 4 — Finish

### - [x] T13: UI completion

**Description:** Boxed warnings go in a callout pinned above the answer (with an icon and a heading, not color alone). Clicking a citation chip opens the rendered page image. Flagged citations show a warning icon with a text label. The footer shows each label's manufacturer, revision date and PDF link. Add example-question chips, loading and error states, and keyboard focus order and visible focus.

**Acceptance criteria:**
- [ ] All 5 demo questions work through the UI, including the page image for a citation
- [ ] The whole flow works with the keyboard alone (Tab, Enter, Esc closes the page view)
- [ ] `npm run build && npm run lint` pass

**Verification:** manual run of the demo script; Lighthouse accessibility ≥ 90 on the page
**Dependencies:** T8
**Files:** `web/src/App.tsx`, `web/src/components/BoxedWarning.tsx`, `web/src/components/PageViewer.tsx`, `web/src/components/CitationChip.tsx`, `web/src/components/LabelFooter.tsx`
**Scope:** M

### - [ ] T15: Final test-split evaluation

**Description:** Freeze the code and gold set. Run RAG and baseline once on the 45 test questions, then run the judge. The author hand-grades a stratified 9 questions (accuracy and every citation). Report judge–human agreement. If it's below 85%, revise the judge on dev and rescore. Commit the raw outputs and `summary.md`.

**Acceptance criteria:**
- [ ] `eval/results/test-rag-hybrid.jsonl`, `test-baseline.jsonl` and `summary.md` are committed
- [ ] `summary.md` shows the three headline metrics against their targets, the reported metrics, the per-category breakdown, RAG vs baseline, and judge–human agreement
- [ ] No gold edits after the run, unless a separate commit documents the change and both scores are reported

**Verification:** `uv run python -m eval.report --split test`; `git log eval/questions.jsonl` shows its last change before the results commit
**Dependencies:** T12, T9
**Files:** `eval/results/*`, `eval/human_grades.csv`
**Scope:** S (plus about half a day of human grading)

### - [x] T16: README

**Description:** Cover the project summary, setup (`uv sync`, `.env`, `download`, `build_index`, API, UI), how to run the tests and the eval, the disclaimer, a results table copied from `summary.md`, known limits (PLR only, one label per drug, no off-label coverage) and the Gemini data note.

**Acceptance criteria:**
- [ ] A fresh clone following the README reaches a working UI (the commands are checked by running them)
- [ ] The results table matches `summary.md`

**Verification:** follow the README from a clean checkout (including `uv run pytest` before `download`)
**Dependencies:** T13, T14, T15
**Files:** `README.md`
**Scope:** XS

### Checkpoint D — complete
- [ ] Every Success Criterion in SPEC is met, or any miss is stated in the README
- [ ] All tests and lints pass, and the work is committed
