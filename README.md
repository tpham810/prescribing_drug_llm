# Prescribing Drug LLM

A label-grounded RAG application that answers natural-language questions about one drug, or a pair of drugs, using a curated corpus of 28 FDA Prescribing Information PDFs from DailyMed. Every claim is backed by a deterministic quote check against the retrieved label chunk, with section, page, and verbatim quote citations plus rendered PDF page previews.

> **Disclaimer:** Educational use only. Not medical advice. Answers come only from the FDA label shown. Do not enter patient information.

## Setup

1. **Install Python dependencies** (`uv` with Python 3.14):
   ```bash
   uv sync
   ```
2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Set GROQ_API_KEY (default model: GROQ_MODEL=qwen/qwen3.8-27b)
   # and optionally GEMINI_API_KEY (GEMINI_MODEL=gemini-3.8-flash)
   ```
3. **Download the 28 FDA label PDFs** into `data/raw/`:
   ```bash
   uv run python -m prescribing_drug_llm.download
   ```
4. **Parse, chunk, and build the ChromaDB index** (`data/processed/chunks.jsonl` + `data/index/chroma/`):
   ```bash
   uv run python -m prescribing_drug_llm.build_index
   ```
5. **Run the FastAPI backend** (on `:8000`):
   ```bash
   uv run uvicorn prescribing_drug_llm.api:app --reload
   ```
6. **Run the React UI** (on `:5173`, proxying `/api` to `:8000`):
   ```bash
   cd web && npm install && npm run dev
   ```

## Tests & Linting

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
cd web && npm test && npm run build && npm run lint
```

## Evaluation

Once `eval/questions.jsonl` is populated (T9):

```bash
uv run python -m eval.run --system rag-dense --split dev --model gemini
uv run python -m eval.run --system rag-hybrid --split dev --model gemini
uv run python -m eval.run --system baseline --split dev --model gemini
uv run python -m eval.report --split dev
```

Pass `--model qwen` to evaluate Qwen via Groq instead of Gemini (`--model gemini` is the default in `eval.run`).

For the final test-split run (T15):

```bash
uv run python -m eval.run --system rag-hybrid --split test --model gemini
uv run python -m eval.run --system baseline --split test --model gemini
uv run python -m eval.report --split test
```

### Evaluation Results

Results will be written to `eval/results/summary.md` after running `eval.report` on `eval/questions.jsonl` (T15). Target metrics from `SPEC.md`:
- **Answer accuracy:** ≥ 80%
- **Citation support:** ≥ 90%
- **Abstention correctness:** ≥ 80%

## Features & Known Limits

- **Model switching & follow-up context:** The UI defaults to Qwen (`qwen/qwen3.8-27b` via Groq) and lets you switch to Gemini (`gemini-3.8-flash`). Once a drug is matched, its context stays active for follow-up questions (with removable context pills and in-memory conversation history).
- **Rate limiting:** `/api/ask` is limited to 30 requests/minute and `/api/labels/{drug_id}/pages/{page_num}` to 60 requests/minute per client IP.
- **PLR format only:** Section detection relies on numbered PLR sections (`1`–`17`, plus `BOXED WARNING`).
- **One label per drug:** Maps generics and brands in `data/drugs.csv` to a single DailyMed label per drug.
- **No off-label coverage:** Questions not addressed by the FDA label return `not_in_label` or `low_confidence`, and out-of-corpus drugs return `drug_not_found`.
- **At most 2 drugs per question:** Multi-drug class queries ("all statins") are out of scope for V1.

## LLM Data Note

The selected LLM API (`GROQ_API_KEY` for Qwen 3.8 by default, or `GEMINI_API_KEY` when Gemini is selected) receives only the user's question text and the retrieved FDA label excerpts. Questions are not logged to disk or application logs, and no patient data should be entered.
