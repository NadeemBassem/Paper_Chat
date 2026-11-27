# PaperChat

A PDF-grounded Retrieval-Augmented Generation (RAG) chatbot built with **Python / FastAPI, React, ChromaDB, and Gemini/OpenAI API adapters**.

## Overview & Current Status

- **End-to-End Local & Cloud-Tested Build:** Full PDF ingestion, per-page chunking, vector retrieval, inline citation verification (`[S1]`), persistent SQLite session history, and a responsive React UI.
- **Real LLM & Embedding Verification:** Tested end-to-end with Google's Gemini API (`gemini-3.5-flash-lite` + `gemini-embedding-001`) across standard handbooks, multi-document policy conflicts, 30-page needle-in-a-haystack documents, Arabic text edge cases, and indirect prompt-injection test cases. Full test logs are documented in `docs/ACCEPTANCE.md`.
- **Offline Fixture Mode Included:** Ships with a deterministic offline `fixture` mode so reviewers can run the entire stack, automated test suite, and UI without configuring external API keys.
- **Recorded Walkthrough:** Includes a full end-to-end demonstration recording (`demo/real-gemini-demo-full.mp4`) showing live Gemini document indexing, grounded Q&A, follow-up query rewriting, abstention on missing facts, and mobile responsiveness.

## Requirements

- **Python:** 3.10–3.13 (64-bit). *Note: Some pinned dependencies (`numpy`, `onnxruntime`) do not yet ship prebuilt wheels for Python 3.14; on Windows, select 3.13 via `py -3.13`.*
- **Node.js:** 20+ (verified on Node.js 22).
- Designed as a single-process local assessment application bound to `localhost`.

## Quick Start (Offline Fixture Mode — Zero API Keys Needed)

### 1. Start the Backend (`backend/`)

```bash
cd backend
python -m venv .venv

# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.lock.txt
cp .env.example .env

# Windows PowerShell:
# .venv\Scripts\Activate.ps1
# (Get-Content requirements.lock.txt) | Where-Object { $_ -notmatch '^\s*uvloop' } | Set-Content requirements.win.txt
# pip install -r requirements.win.txt
# Copy-Item .env.example .env

python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

### 2. Start the Frontend (`frontend/`)

```bash
cd frontend
npm ci
npm run dev
```

Open `[http://127.0.0.1:5173](http://127.0.0.1:5173)` in your browser (FastAPI Swagger docs are available at `[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)`).

1. Upload `demo/team-handbook.pdf`.
2. Ask `What is the annual leave allowance?`.
3. Expand the source card (`SOURCES · VERIFY THE EVIDENCE`) to inspect the retrieved passage and physical PDF page number.
4. Ask a follow-up such as `And when does the office open?`.
5. Switch to **General chat** to test the separate non-grounded conversation timeline.

> **Note on Fixture Mode:** `PROVIDER=fixture` uses deterministic hashed bag-of-words vectors (`hash256-v1`) and returns quoted excerpts directly. Keep `MAX_DISTANCE=0.95` (as in `.env.example`) when testing fixture mode.

## Running with Gemini API (Free Tier)

1. Generate an API key from [Google AI Studio](https://aistudio.google.com/apikey) on a Free-tier project (copy the full key starting with `AQ.` from the key detail view).
2. Stop the backend, update `backend/.env`:

```dotenv
PROVIDER=gemini
GEMINI_API_KEY=your-key-here
GEMINI_FREE_TIER_CONFIRMED=true
GEMINI_CHAT_MODEL=gemini-3.5-flash-lite
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
MAX_DISTANCE=0.65
```

3. Click **Clear workspace** in the UI (or delete `backend/data/`) so Chroma creates a fresh 768-dimensional vector collection for Gemini embeddings, restart the backend, and re-upload your PDF.

## Running with OpenAI API

Stop the backend and update `backend/.env`:

```dotenv
PROVIDER=openai
OPENAI_API_KEY=your-key-here
CHAT_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small
MAX_DISTANCE=0.65
```

Restart the backend and clear the workspace before uploading documents so vector collections are not mixed.

## Running Automated Verification

### Backend Unit & Contract Tests (`pytest`)

```bash
cd backend
.venv/bin/python -m pytest -q
# Windows: .venv\Scripts\python -m pytest -q
```

### Frontend Build & End-to-End Browser Verification (`Playwright`)

```bash
cd frontend
npm run build
npx playwright install chromium
node verify.mjs
```

## Architecture

```text
React UI (Vite)
  │ HTTP JSON / multipart PDF upload
FastAPI Routes & Input Validation
  ├── SQLite: session registry, document metadata, bounded chat history + citations
  ├── pypdf: page-by-page text extraction
  ├── Chunker: overlapping character windows within each physical page
  ├── Embedding Adapter ──▶ ChromaDB local persistent collection (cosine space)
  └── Retrieval ──▶ Evidence-grounded prompt ──▶ LLM ──▶ Citation parser ──▶ UI
```

See `docs/ARCHITECTURE.md` for design decisions and tradeoffs, and `docs/ACCEPTANCE.md` for real-model evaluation results.

### API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Service health and active provider status |
| `POST` | `/api/sessions` | Create a new isolated workspace session |
| `GET` | `/api/sessions/{id}` | Retrieve session documents and last 12 messages with citations |
| `POST` | `/api/sessions/{id}/documents` | Upload and index a PDF (`multipart/form-data`) |
| `POST` | `/api/sessions/{id}/chat` | Query documents (`mode="documents"`) or chat (`mode="general"`) |
| `DELETE` | `/api/sessions/{id}` | Delete session vectors, metadata, and message history |

### Project Structure

```text
backend/app/config.py       Typed environment settings and safety limits
backend/app/main.py         FastAPI endpoints, magic-byte validation, error boundary
backend/app/providers.py    Gemini, OpenAI, and Fixture adapters
backend/app/rag.py          PDF ingestion, chunking, retrieval, and citation grounding
backend/app/storage.py      SQLite persistence for sessions, docs, and history
backend/tests/              Automated unit & SDK contract test suite
frontend/src/               React 19 UI and responsive CSS
frontend/verify.mjs         Playwright end-to-end UI & layout verifier
demo/                       Sample PDFs, edge-case test suite, screenshots, and demo video
docs/                       Architecture notes, acceptance checklist, and verification log
```

## Engineering Tradeoffs & Known Limits

- **Local Single-User Scope:** Designed for localhost evaluation without user authentication or distributed rate limiting. A single `threading.Lock()` serializes mutations to keep SQLite and Chroma operations deterministic.
- **Text-Based PDFs Only:** Uses `pypdf` without an OCR pipeline. Scanned/image-only PDFs are detected and rejected with a clear message rather than indexed silently.
- **Resource Bounds:** Uploads are capped at 10 MB, 100 pages, 400 chunks, and 20 PDFs per session.
- **Per-Page Chunking:** Splitting text within page boundaries (1,200 chars, 200 overlap) guarantees accurate physical page numbers in citations, at the cost of occasionally splitting paragraphs that span across a page break.
- **Citation Verification:** The backend enforces that every `[S#]` tag in the response maps to an actual retrieved chunk and rejects hallucinated source IDs, though syntactic citation matching does not guarantee full semantic entailment.
- **Bounded Context:** Stores full history in SQLite until workspace deletion, passing up to the last 6 same-mode turns for query rewriting and up to 8 turns for answer generation.
