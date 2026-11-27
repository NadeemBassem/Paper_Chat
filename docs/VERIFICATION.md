# Verification Log

## Automated Backend Suite (`pytest`)

- **20 unit and SDK contract tests passing** (`backend/tests/`):
  - `test_app.py`: End-to-end API lifecycle, PDF ingestion, citation grounding, session isolation, path sanitization, encrypted/blank PDF rejection, fail-closed invalid citation handling, visual-order Arabic number safeguard, and workspace deletion.
  - `test_gemini.py`: Verifies `google-genai` SDK request payloads (`RETRIEVAL_DOCUMENT` vs `RETRIEVAL_QUERY` task types, 768-dim output config, `MINIMAL` thinking level, `model` role mapping, system instructions, and free-tier confirmation guard) via `httpx.MockTransport`.
  - `test_provider.py`: Verifies OpenAI Responses API payload structure (`store=False`, bounded output tokens) and deterministic fixture embeddings.

## Frontend & Browser Verification (`Playwright`)

- Verified production bundle (`npm run build`) with Vite 6 and React 19.
- Executed automated Chromium checks across desktop (`1365x950`) and mobile (`390x844`) viewports (`frontend/verify.mjs` & `frontend/verify-real.mjs`):
  - Zero uncaught page exceptions (`pageerror`).
  - Zero horizontal overflow on mobile viewports (`scrollWidth <= innerWidth`).
  - Confirmed state persistence across hard browser reloads and strict separation between `Ask documents` and `General chat` timelines.

## Live Gemini API Acceptance Run

- Verified end-to-end with `gemini-3.5-flash-lite` and `gemini-embedding-001` across all sample and adversarial PDFs in `demo/` and `demo/test-pdfs/`.
- Captured desktop/mobile screenshots (`demo/01-desktop-empty.png` through `demo/04-mobile.png`) and full walkthrough video (`demo/real-gemini-demo-full.mp4`).
