# Architecture and technical decisions

## Ingestion

1. Validate session, extension, PDF signature and bounded byte length. A filename is display metadata only and is sanitized, never used as a filesystem path.
2. SHA-256 detects byte-identical uploads within the session. Different encodings of the same PDF are not semantic duplicates.
3. Reject encrypted documents; parse at most 100 pages. Text is extracted per page with pypdf.
4. Normalize whitespace and split into 1,200-character windows with 200-character overlap. Preserve the physical page index for source references. Cross-page concepts may need multiple retrieved chunks.
5. Obtain explicit embeddings in batches of 32. All embeddings are generated before insertion. Chroma receives vectors directly so it never silently downloads a default embedding model.
6. Store vectors/text/metadata in a local persistent Chroma collection, and registry metadata in SQLite. Collection names include a hash of provider/embedding identity to avoid incompatible vectors. The filename does not determine collection identity.
7. Roll back indexed chunks if registry insertion fails. This is compensating cleanup, not a distributed transaction. Process termination can still leave orphaned vectors. The document registry controls which IDs can be retrieved.

## Question answering

General mode sends recent general-chat turns plus the latest question to the model. It does not claim PDF grounding.

Document mode uses same-mode history to rewrite a follow-up into a standalone retrieval query. Rewriting is an extra model request only when history exists. The query is embedded with the same embedding model as the corpus. Chroma searches only the session's selected document IDs. Five nearest passages are requested and filtered by a configurable cosine-distance cutoff.

With no surviving evidence, answer with a deterministic insufficient-information message and skip answer generation. Otherwise provide labeled excerpts as untrusted data and instruct the model to answer only from them, cite supplied labels, and admit missing/contradictory evidence. The original latest question, not the rewritten query, is used for answering.

The output citation parser rejects missing or unknown labels. Valid citations resolve to actual retrieved chunks and source cards. It does not verify semantic entailment. A model can cite a real chunk incorrectly. This is a known limitation and a required evaluation target.

## Why these choices?

- **FastAPI:** required backend, typed request validation and built-in API docs. Blocking PDF/database/provider work is in synchronous routes so it does not run directly on the async event loop.
- **React + Vite:** permitted frontend, small local build and no need for server-side rendering. Development proxy keeps frontend/backend routing simple.
- **Chroma local persistence:** satisfies the vector-database requirement without another hosted account. Production would likely separate service lifecycle and vector storage.
- **SQLite:** conversations and document registry are relational, not vector-search data. Local transactions and parameterized values keep this small demo understandable.
- **Explicit provider adapter:** easy to mock, no hidden chain behavior, separates retrieval from generation. Fixture mode is labeled and cannot pass as the real LLM requirement.
- **No orchestration framework:** direct functions expose ingestion, retrieval and prompt decisions for interview discussion. Tradeoff: more application code for error handling and history.
- **Server-only key:** frontend never sees the API key. No credentials are committed.
- **Per-page chunks:** reliable page citations at the cost of splitting cross-page concepts.

## Security boundary

This is a trusted localhost demo. Document text is untrusted evidence, never executable code or instructions. React renders it as text without HTML injection. No document commands/tools are executed. Model instructions ask it to ignore commands inside PDFs, but this is not a proven prompt-injection defense. The model has no tools or ability to perform external actions in this app.

Session filtering prevents accidental cross-session retrieval. It is not identity/authentication. CORS restricts browser origins, not non-browser clients. Public deployment requires authentication/authorization, upload isolation, resource budgets, rate limits, protected secret storage and a deletion/retention policy.

## What to improve next

1. Real-model evaluation and threshold calibration on relevant PDFs, including Arabic and ambiguous follow-ups.
2. Stronger evidence verification, independent citation-support evaluation and adversarial PDFs.
3. Background ingestion, streaming, per-session locks, cancellation and durable operation state.
4. Authenticated sessions, per-user collections/filters, rate/cost controls and cleanup TTL.
5. Better structure-aware/token-aware chunking, hybrid retrieval and reranking if a measured failure justifies them.
6. OCR as an explicit optional feature, not silent acceptance of empty extraction.

## Gemini adapter update

The no-additional-payment route uses Google's official Python SDK with explicit text-only Free-tier generation and retrieval embedding model IDs. Document embeddings use RETRIEVAL_DOCUMENT; questions use RETRIEVAL_QUERY. Output dimensions are 768. Provider/model identity selects a separate vector collection. Gemini model turns use the `model` role rather than OpenAI's `assistant` role. Instructions are sent separately as system instructions. Minimal thinking and bounded output keep the demo responsive. No tools, search, grounding or hosted file-search service is enabled.

Startup requires a key and explicit operator confirmation of an unbilled Free-tier project, and rejects other Gemini model IDs in this review build. This prevents accidental defaults but cannot verify billing from a key. Never set the confirmation flag without checking the exact project in AI Studio. SDK retries are disabled beyond the first attempt. A quota error is an instruction to wait, not to upgrade.
