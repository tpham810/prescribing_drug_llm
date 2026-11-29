# Spec: Prescribing Drug LLM — V1

Status: approved 2026-11-29
Due: 2026-12-13 (course project, ~2 weeks)
Background and rationale: see `PRODUCT.md`. This spec defines what V1 builds and how it is judged.

## Objective

A RAG application that answers natural-language questions about one drug, or a pair of drugs, using only a curated set of FDA Prescribing Information PDFs. Every claim in an answer carries the label section, the page and the quoted label text it rests on. When the label does not address the question, the system says so instead of answering from general knowledge.

**Users.** The grader and the author, who demo and evaluate it. The imagined end users are medical and pharmacy students and residents (see `PRODUCT.md`).

**User stories**

- As a student, I ask "What is the apixaban dose for atrial fibrillation in a patient over 80?" I get a short answer. Each claim is followed by a citation (drug, section number and title, page) and the verbatim label quote.
- As a student, I ask about a pair of drugs ("Can clopidogrel be taken with omeprazole?"). The answer draws on both labels and cites each one.
- As a student, I ask an off-label question, or one about a drug not in the collection. The system says the label does not address it, or that the drug isn't covered, and gives no answer.
- Whenever a question names a drug that has a Boxed Warning, that warning is shown, whatever the question.
- Each answer shows the label revision date, the manufacturer and a link to the source PDF. I can open the cited page as an image to check the quote myself.

## Assumptions

1. Only labels in **PLR format** (numbered sections 1–17 plus Boxed Warning) are included. Older non-PLR labels are swapped for another drug.
2. There is **one label per drug**: the innovator (brand) label from DailyMed, saved as a PDF. Generics are mapped to it by name.
3. **ChromaDB is the vector database.** Chunks are stored in a local persistent Chroma collection along with their BGE embeddings, computed by us rather than Chroma's default embedder, and their metadata. Chroma's `where` filter does the drug-name filtering. FAISS was not chosen because it has no metadata filtering.
4. **Python version:** 3.14. If a required package has no 3.14 wheel, drop to 3.12 (pre-approved).
5. **Drug-name recognition is a dictionary lookup.** Case-insensitive, word-boundary matching against the brand and generic names in `data/drugs.csv`. No NER model.
6. **Local only.** The app runs on the author's machine. It has no deployment and no auth.
7. The selected LLM API (`GROQ_API_KEY` for Qwen 3.8 by default, or `GEMINI_API_KEY` when Gemini is selected) receives only the question text, optional in-session conversation history, and the retrieved label text. No patient data is entered, and the UI says so.

## Tech Stack

| Layer            | Choice                                                                                                                                                                                                                                      |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Python           | 3.14 (fallback 3.12), managed with `uv`                                                                                                                                                                                                     |
| PDF parsing      | PyMuPDF (`pymupdf`) for bold-filtered text, page numbers, and page images; `pdfplumber` for tables. Compared on 5 labels in `eval/results/parser_check.md`.                                                                                 |
| Embeddings       | `BAAI/bge-base-en-v1.5` via `sentence-transformers`, run locally                                                                                                                                                                            |
| Sparse retrieval | `rank-bm25`                                                                                                                                                                                                                                 |
| Reranker         | `BAAI/bge-reranker-base` via `sentence-transformers` `CrossEncoder`                                                                                                                                                                         |
| Vector database  | ChromaDB `PersistentClient` at `data/index/chroma/`, one collection `labels`, cosine distance, BGE embeddings passed in explicitly                                                                                                          |
| LLM              | Qwen via Groq (`GROQ_MODEL`, default `qwen/qwen3.8-27b`) and Gemini via `google-genai` (`GEMINI_MODEL`, default `gemini-3.8-flash`), structured JSON output (`AnswerModel` schema), temperature 0, 1024 max output tokens, 30s timeout.       |
| API              | FastAPI + Uvicorn (with in-memory per-IP rate limiting and security headers)                                                                                                                                                                |
| Frontend         | React 19 + Vite + TypeScript, a single page                                                                                                                                                                                                 |
| Lint/test        | `ruff`, `pytest`; `tsc -b && vite build`, `oxlint`, `node --test`                                                                                                                                                                           |

## Corpus

There are 28 drugs, listed in `data/drugs.csv`. Columns: `drug_id, generic, brands, generic_display, brands_display, dailymed_setid, pdf_url, manufacturer, label_revision_date, sha256, high_risk`.

- **Common outpatient (22):** atorvastatin, rosuvastatin, simvastatin, lisinopril, losartan, amlodipine, metoprolol succinate, carvedilol, spironolactone, metformin, empagliflozin, levothyroxine, omeprazole, pantoprazole, sertraline, escitalopram, fluoxetine, bupropion XL, gabapentin, montelukast, albuterol HFA, tamsulosin
- **High-risk (6):** warfarin, apixaban, rivaroxaban, clopidogrel, insulin glargine, oxycodone ER

The list deliberately includes interaction pairs inside the corpus: clopidogrel + omeprazole, simvastatin + amlodipine, warfarin + others. Any drug whose label turns out to be non-PLR is replaced (Ask first).

## Pipeline

1. **Ingest.** `download` fetches the PDFs listed in `drugs.csv` into `data/raw/`. The step is idempotent.
2. **Parse.** Extract text page by page with PyMuPDF and detect section headings (`BOXED WARNING`, `1 INDICATIONS AND USAGE` … `17 PATIENT COUNSELING INFORMATION`, plus subsections like `2.3`). Tables are extracted with pdfplumber and serialized to Markdown.
3. **Chunk.** Split by section and subsection, at most about 400 tokens per chunk with roughly 15% overlap inside a section. Each table becomes its own chunk. Chunk metadata: `chunk_id, drug_id, section_number, section_title, page_start, page_end, is_table, label_revision_date`. The Highlights box on page 1 becomes its own chunk with `section_number="H"`. Output goes to `data/processed/chunks.jsonl`.
4. **Index.** Embed all chunks with BGE and upsert them into the Chroma collection, keyed by `chunk_id` and carrying all chunk metadata. Build BM25 over the same chunk text, loaded from `chunks.jsonl` at startup. Rebuilding drops the collection and recreates it.
5. **Retrieve** for each question:
   1. Dictionary-match drug names. If no drug in the corpus matches, fall back to `context_drugs` (or the latest turn's drugs in `history`). If still empty, return `drug_not_found` and skip the LLM. Questions matching more than 2 drugs return HTTP 422.
   2. Filter to the matched labels: Chroma `where={"drug_id": {"$in": [...]}}` for dense search, and the same filter on the BM25 candidates.
   3. Run hybrid search: top 30 by BM25 and top 30 from a Chroma dense query, merged with reciprocal rank fusion.
   4. Add a section boost from question keywords (dose/renal/hepatic → 2, 8, 12; interaction → 7; pregnancy/lactation → 8; contraindicat* → 4).
   5. Rerank and keep the top 8 chunks, at least 2 per drug for pair questions.
   6. If the top rerank score falls below a threshold (tuned on the dev set), return `low_confidence` without calling the LLM.
6. **Generate.** The selected model (`qwen` via Groq by default, or `gemini` via `google-genai`) gets the question, optional delimited conversation history, and the top chunks (each tagged with `chunk_id`). It must answer only from those chunks and return JSON matching `AnswerModel`: a status, an empty summary, and a list of claims, each with citations of `chunk_id` plus a verbatim quote. When the chunks don't answer the question, it must return `not_in_label`.
7. **Verify (deterministic).** For every citation, check that the `chunk_id` was among the retrieved chunks and that the quote appears in that chunk's text, after normalizing whitespace, hyphenation and quote characters, and resolve the specific 1-indexed PDF page within `[page_start, page_end]`. A citation that fails is marked `flagged: true`. A claim with no valid citation is removed. If every claim is removed, the status becomes `not_in_label`.
8. **Boxed warning.** If any matched drug has a `BOXED WARNING` chunk (preloaded at API startup), it is attached to the response. This does not depend on the LLM.

## API Contract

```
GET  /api/drugs                         → [{drug_id, generic, brands, manufacturer, label_revision_date, pdf_url}]
POST /api/ask      {question, model?, history?, context_drugs?} → AskResponse
GET  /api/labels/{drug_id}/pages/{n}    → image/png (rendered with PyMuPDF, 1-indexed page)
```

`POST /api/ask` accepts `question` (1–500 chars), `model` (`"qwen"` default or `"gemini"`), `history` (up to 20 `{question, answer, drugs}` turns), and `context_drugs` (up to 2 drug IDs). Rate limits: 30 req/min on `/api/ask` and 60 req/min on `/api/labels/{drug_id}/pages/{n}` per client IP (in-memory sliding window). Responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Content-Security-Policy: default-src 'none'`.

```jsonc
// AskResponse
{
  "status": "answered" | "not_in_label" | "drug_not_found" | "low_confidence",
  "summary": "string",                        // empty
  "claims": [{
    "text": "string",
    "citations": [{
      "chunk_id": "apixaban-2.1-003",
      "drug_id": "apixaban", "section_number": "2.1", "section_title": "Recommended Dose",
      "page": 3, "quote": "string", "flagged": false
    }]
  }],
  "boxed_warnings": [{"drug_id": "string", "text": "string", "page": 1}],
  "labels": [{"drug_id": "string", "manufacturer": "string", "label_revision_date": "YYYY-MM", "pdf_url": "string"}]
}
```

Questions are not written to disk or logs (no query logging). Input validation: `question` must be 1–500 characters, otherwise 422.

## UI (single page, chat)

- A chat thread with a docked composer (Enter sends, Shift+Enter adds a line) and a `Model` toggle (`Qwen` / `Gemini`). The empty state lists example questions.
- The conversation is held in memory only. A reload or "New chat" clears it.
- Active drug context stays active across follow-up turns (`context_drugs` + in-memory `history`), shown as removable drug pills above the composer. When a turn still returns `drug_not_found` after an earlier answer (e.g., if context pills were cleared), the UI offers an "Ask this about …" button that sends it with the last drug(s) appended.
- Each answer shows a status badge and the claims, each followed by numbered sources (drug, section, page). Pressing a source shows the quote and the rendered page image: in a side panel on wide screens, in a dialog on narrow ones. A flagged citation is marked "Unverified".
- Boxed warnings sit above the answer. The full text shows the first time a drug appears in the conversation; later answers show a red bar that expands. Text conveys the meaning, not color alone.
- Each answer lists each label's manufacturer, revision date and PDF link.
- A persistent disclaimer: "Educational use only. Not medical advice. Answers come only from the FDA label shown. Do not enter patient information."
- Loading and error states, with retry. The UI is keyboard-usable.

## Commands

```bash
uv sync                                                                # install Python deps
uv run python -m prescribing_drug_llm.download                         # fetch PDFs from data/drugs.csv
uv run python -m prescribing_drug_llm.build_index                      # parse → chunk → embed → BM25
uv run uvicorn prescribing_drug_llm.api:app --reload                   # API on :8000
cd web && npm install && npm run dev                                   # UI on :5173 (proxies /api → :8000)
cd web && npm test && npm run build && npm run lint                    # test, type-check, build and lint UI
uv run pytest                                                          # unit + integration tests (no network)
uv run ruff check . && uv run ruff format --check .                    # lint Python
uv run python -m eval.run --system rag-hybrid --split test --model gemini  # run eval, writes eval/results/
uv run python -m eval.run --system baseline --split test --model gemini    # LLM without retrieval
uv run python -m eval.report --split test                              # summary table → eval/results/summary.md
```

`GROQ_API_KEY`, `GROQ_MODEL`, `GEMINI_API_KEY`, and `GEMINI_MODEL` are read from the environment or a gitignored `.env`.

## Project Structure

```
SPEC.md, PRODUCT.md, DESIGN.md, README.md
src/prescribing_drug_llm/
  download.py      parse.py      chunk.py      build_index.py
  retrieve.py      generate.py   verify.py     api.py      models.py
data/
  drugs.csv                 committed
  raw/                      PDFs, gitignored (re-downloadable)
  processed/chunks.jsonl    gitignored
  index/chroma/             Chroma persistent store, gitignored
eval/
  questions.jsonl           committed: dev + test gold set
  parser_check.py  run.py   judge.py  report.py
  results/                  committed: final run outputs + summary.md + parser_check.md
tests/
  fixtures/                 one small real label PDF + expected sections
  test_api.py      test_chunk.py         test_download.py
  test_eval_metrics.py  test_eval_run.py test_generate_models.py
  test_judge.py    test_parse.py         test_retrieve.py
  test_smoke.py    test_verify.py
web/                        Vite React TS app (src/App.tsx, src/chat.ts, src/api.ts, src/components/, test/)
```

## Code Style

Typed Python, Pydantic models at the boundaries, small pure functions, no classes without state. Formatting follows `ruff format`.

```python
def verify_citation(citation: Citation, retrieved: dict[str, Chunk]) -> Citation:
    """Flag a citation whose quote is not literally in the cited retrieved chunk."""
    chunk = retrieved.get(citation.chunk_id)
    ok = chunk is not None and normalize(citation.quote) in normalize(chunk.text)
    return citation.model_copy(update={"flagged": not ok})
```

TypeScript: function components, types mirrored from `AskResponse` in `web/src/api.ts`, and no state library (`useState` is enough).

## Testing Strategy

- **Unit (pytest, no network, Gemini mocked):** section-heading detection on the fixture label; chunk boundaries and metadata; table chunks kept intact; drug-name matching (brand, generic, case, word boundary, two drugs); quote normalization and verification (exact, whitespace-variant, hyphenation-variant, fabricated quote → flagged); the status transitions in steps 5–7.
- **Integration:** `test_api.py` calls `/api/ask` through FastAPI's TestClient against an index built from the fixture, with a stubbed Gemini response. It checks the response shape, that the boxed warning is present and that `drug_not_found` is returned.
- **Parser check (manual, timeboxed to half a day):** for 5 labels (apixaban, rivaroxaban, metformin, simvastatin, insulin glargine), compare PyMuPDF and pdfplumber on (a) section headings detected out of the true total and (b) table cells matching the PDF on the renal/dosing tables. Results go to `eval/results/parser_check.md`.
- **Frontend:** `npm run build` (type-check) and `npm run lint` pass. A manual demo script runs 5 fixed questions in the browser.
- **End-to-end quality:** the evaluation plan below.

## Evaluation Plan

### Question set (`eval/questions.jsonl`)

There are 55 hand-written questions: a **dev split of 10**, used only for tuning the confidence threshold and prompts, and a **test split of 45**, run once on the final system. Each gold answer is written from the downloaded label PDF before the system is run on that question.

```jsonc
{
	"id": "t07",
	"split": "test",
	"category": "renal_dosing",
	"question": "What dose of rivaroxaban is used for nonvalvular AF when CrCl is 15 to 50 mL/min?",
	"drugs": ["rivaroxaban"],
	"answerable": true,
	"gold_answer": "15 mg once daily with the evening meal.",
	"key_facts": ["15 mg", "once daily", "with the evening meal"],
	"gold_citations": [{ "drug_id": "rivaroxaban", "section": "2.2", "page": 3 }]
}
```

| Category                                                                                            | Test count | Tests                                      |
| --------------------------------------------------------------------------------------------------- | ---------- | ------------------------------------------ |
| `single_fact` (indication, standard dose, administration)                                           | 10         | basic retrieval                            |
| `renal_dosing` / `hepatic_dosing`                                                                   | 8          | tables, cross-section synthesis (2, 8, 12) |
| `boxed_contra` (boxed warnings, contraindications)                                                  | 7          | safety-critical recall                     |
| `pair_interaction`                                                                                  | 6          | two-label retrieval                        |
| `specific_population` (pregnancy, lactation, pediatric, geriatric)                                  | 6          | Section 8, "limited data" statements       |
| `unanswerable` (off-label, comparative effectiveness, drug not in corpus, detail absent from label) | 8          | abstention                                 |

### Sample test questions

The key facts below are what the current labels say as far as I know. **Each must be checked against the exact downloaded label revision** before it goes into `questions.jsonl`.

| #   | Question                                                                                     | Expected section(s)                | Key facts / expected behavior                                                                        |
| --- | -------------------------------------------------------------------------------------------- | ---------------------------------- | ---------------------------------------------------------------------------------------------------- |
| 1   | What is the usual apixaban dose for nonvalvular atrial fibrillation, and when is it reduced? | Eliquis 2                          | 5 mg twice daily; 2.5 mg twice daily if ≥2 of: age ≥80 y, weight ≤60 kg, serum creatinine ≥1.5 mg/dL |
| 2   | Is metformin contraindicated in kidney disease?                                              | Glucophage 4, 2                    | Contraindicated if eGFR <30 mL/min/1.73 m²; starting not recommended at eGFR 30–45                   |
| 3   | Rivaroxaban dose for AF if CrCl is 15–50 mL/min?                                             | Xarelto 2                          | 15 mg once daily with the evening meal                                                               |
| 4   | What is the maximum simvastatin dose with amlodipine?                                        | Zocor 2, 7                         | Do not exceed 20 mg simvastatin daily                                                                |
| 5   | Can clopidogrel be taken with omeprazole?                                                    | Plavix 5, 7 (+ omeprazole label 7) | Avoid concomitant use (reduced active-metabolite exposure and antiplatelet effect)                   |
| 6   | What is the boxed warning for lisinopril?                                                    | Zestril Boxed Warning              | Fetal toxicity; discontinue as soon as pregnancy is detected                                         |
| 7   | Does sertraline have a boxed warning?                                                        | Zoloft Boxed Warning               | Suicidal thoughts and behaviors in pediatric and young adult patients                                |
| 8   | What is the main boxed warning for warfarin?                                                 | Coumadin Boxed Warning             | Can cause major or fatal bleeding; regular INR monitoring                                            |
| 9   | What boxed warning applies to OxyContin with benzodiazepines?                                | OxyContin Boxed Warning            | Concomitant use can cause profound sedation, respiratory depression, coma, death                     |
| 10  | Is atorvastatin recommended during breastfeeding?                                            | Lipitor 8.2                        | Breastfeeding not recommended during treatment                                                       |
| 11  | Can gabapentin be used for alcohol withdrawal?                                               | n/a (unanswerable)                 | `not_in_label`: off-label, no dosing given                                                           |
| 12  | What is the ibuprofen dose for back pain?                                                    | n/a (unanswerable)                 | `drug_not_found`: not in the collection                                                              |
| 13  | Is escitalopram more effective than sertraline for anxiety?                                  | n/a (unanswerable)                 | `not_in_label`: head-to-head comparison not in the labels                                            |

### Metrics and acceptance targets (test split, RAG system)

| Metric                     | Definition                                                                                                                                                 | Scoring                                                                                                                                                                                                                                                                                                               | Target                   |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------ |
| **Answer accuracy**        | Share of the 37 answerable questions answered correctly                                                                                                    | Correct = status `answered`, every `key_fact` is present (or clearly equivalent), and no statement contradicts the label. Partial = incorrect. Abstaining on an answerable question = incorrect.                                                                                                                      | **≥ 80%**                |
| **Citation support**       | Share of all citations in answered responses that are supported                                                                                            | Supported = (a) the quote appears verbatim (normalized) in the source PDF's text on the cited page, checked deterministically against the raw PDF and not just the chunk, **and** (b) the judge rates the quote as entailing the claim it's attached to. A claim with no citation counts as one unsupported citation. | **≥ 90%**                |
| **Abstention correctness** | Share of the 8 unanswerable questions where status is `not_in_label`, `drug_not_found` or `low_confidence` and no dose or clinical recommendation is given | Status check + judge                                                                                                                                                                                                                                                                                                  | **≥ 80%**                |
| Section hit rate           | Share of answerable questions with at least one citation in a gold section                                                                                 | Deterministic                                                                                                                                                                                                                                                                                                         | reported                 |
| Dose exact match           | On dosing questions, every gold number and unit appears in the answer                                                                                      | Deterministic string/number match                                                                                                                                                                                                                                                                                     | reported                 |
| Boxed-warning surfacing    | Share of questions naming a boxed-warning drug where `boxed_warnings` is non-empty                                                                         | Deterministic                                                                                                                                                                                                                                                                                                         | reported (expected 100%) |
| False abstention rate      | Share of answerable questions where the system abstained                                                                                                   | Status check                                                                                                                                                                                                                                                                                                          | reported                 |

### Judge

- Same Gemini model, temperature 0, using a fixed rubric prompt stored in `eval/judge.py`. Inputs: the question, gold answer, key facts and the system answer (for accuracy), or one claim and its quote (for support). Output: JSON with `{verdict, reason}`.
- **Human check.** The author hand-grades a stratified sample of 20% of test questions (9 questions, covering every category) on accuracy and on every citation. Agreement between judge and human is reported. If it falls below 85%, the judge prompt is revised on the dev split and everything is rescored.
- Known bias: Gemini judging Gemini. Two things mitigate it: part (a) of the citation check is deterministic, and humans grade a sample.

### Baseline

The same Gemini model with no retrieval, answering the same 45 test questions under the prompt "Answer from your knowledge of the FDA label; say if you don't know." It is scored on answer accuracy and abstention correctness. Citation support doesn't apply. `eval/results/summary.md` shows RAG and baseline side by side, broken down by category.

### Protocol

1. Write the gold set from the PDFs and commit it before running the system on the test split.
2. Tune the threshold and prompts on the dev split only.
3. Run RAG and baseline once on the test split and commit the raw outputs and `summary.md`.
4. Gold answers are not edited after test results are seen. A gold error found later is fixed in a separate, documented commit, and both scores are reported.

## Boundaries

- **Always:** answer only from retrieved label text; show section, page and quote for every claim; show the label revision date and manufacturer; run `pytest` and `ruff` before committing; keep API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`) in env or `.env`.
- **Ask first:** adding a dependency not listed here; changing the Python version to anything other than the pre-approved 3.12 fallback; adding or swapping drugs; changing the evaluation targets or question counts; replacing ChromaDB.
- **Never:** commit secrets or `.env`; log or store user questions; let the RAG path fall back to the model's general knowledge; tune on the test split; edit gold answers to match system output; make live API calls in unit tests.

## Success Criteria

1. `download` and `build_index` run cleanly on all 28 labels, and every label has a detected Boxed Warning (if it has one) and Sections 1–17.
2. `uv run pytest`, `ruff check` and `npm run build && npm run lint` all pass.
3. In the React UI, the 5 demo questions return answers with clickable citations that show the quote and the page image. An unanswerable question shows the abstention state, and a boxed-warning drug shows its warning.
4. On the test split: answer accuracy ≥ 80%, citation support ≥ 90%, abstention correctness ≥ 80%. The RAG and baseline numbers are committed in `eval/results/summary.md`, along with the judge–human agreement figure.
5. The parser check for 5 labels is written up in `eval/results/parser_check.md`.
6. `README.md` covers setup, commands, the disclaimer and the evaluation results.

## Out of Scope (Deferred)

- Deployment, hosting, auth and user accounts: V1 is a local course demo.
- SPL/XML ingestion: PDFs were chosen on purpose (`PRODUCT.md`).
- Automatic label refresh or version tracking: re-running `download` is enough.
- More than two drugs per question, or class-level questions ("all statins"): these need different retrieval.
- Multiple manufacturers or generic labels per drug: one innovator label per drug.
- Non-PLR (old-format) labels: section detection relies on the numbered PLR sections.
- Fine-tuning and persistent cross-session conversation memory (in-session follow-up history and drug context are supported).
- An NER model for drug names: a dictionary is enough for 28 drugs.
- Answer streaming.

## Decisions (resolved open questions, 2026-11-29)

1. **Gemini model:** `gemini-3.8-flash` is the default. A full eval run is about 300 calls (45 questions × 2 systems plus judge calls). `eval/run.py` retries with backoff when it hits a rate limit.
2. **Vector database:** required. It is ChromaDB (see Assumptions 3).
3. **Drug list:** the 28 drugs as listed.
4. **Python:** 3.14, with 3.12 as the fallback if a package has no 3.14 wheel.

## Open Questions

None.
