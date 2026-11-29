# Prescribing Drug LLM — Web UI

React 19 + TypeScript + Vite frontend for FDA Label Prescribing Q&A, styled with the Basel pharmaceutical design system documented in [DESIGN.md](../DESIGN.md).

## Scripts

Run from `web/`:

| Command | Description |
| --- | --- |
| `npm install` | Install frontend dependencies |
| `npm run dev` | Start Vite dev server on `:5173` (proxies `/api` to `http://127.0.0.1:8000`) |
| `npm run build` | Type-check (`tsc -b`) and build production bundle to `dist/` |
| `npm run preview` | Preview the production build locally |
| `npm test` | Run unit tests (`node --test test/*.test.ts`) |
| `npm run lint` | Lint with `oxlint` |

## Structure

- `src/App.tsx` — Main chat thread, model picker (`Qwen` / `Gemini`), active drug context, and citation viewer state
- `src/api.ts` — `POST /api/ask` client and TypeScript types mirroring `AskResponse`
- `src/chat.ts` — Conversation history builder, source numbering, boxed warning tracking, and follow-up helpers
- `src/components/` — `ChatTurn`, `Composer`, `BoxedWarning`, `LabelFooter`, `PageViewer`, `Icons`
- `test/` — Node test runner suites (`api.test.ts`, `chat.test.ts`)
