# Demo Walkthrough Overview (`demo/real-gemini-demo-full.mp4`)

The recorded walkthrough in `demo/real-gemini-demo-full.mp4` demonstrates the complete RAG pipeline running live against Google's Gemini API:

1. **Workspace & Ingestion:** Uploading `demo/team-handbook.pdf` (2 pages), extracting text per page, generating 768-dimensional embeddings via `gemini-embedding-001`, and indexing chunks into ChromaDB.
2. **Grounded Q&A & Citation Inspection:** Asking `"What is the annual leave allowance?"`, receiving the cited answer (`24 days per year [S1]`), and expanding the source card to verify the exact excerpt and page number (`p. 1`).
3. **Contextual Follow-Up Rewriting:** Asking `"And when does the office open?"` to demonstrate standalone query rewriting from bounded conversation history (`nine [S1]`, `p. 1`).
4. **Cross-Page Retrieval:** Asking `"How long do refunds take?"` to retrieve evidence from page 2 (`seven business days after approval [S1]`).
5. **Hallucination Guardrail (Abstention):** Asking an out-of-scope question (`"What is the CEO birthday?"`) and confirming the system refuses to guess when cosine similarity falls outside `MAX_DISTANCE`.
6. **Persistence, Mode Isolation & Responsive UI:** Reloading the browser to confirm SQLite state recovery, switching to `General chat` to verify separate conversation history, and resizing to a mobile viewport (`390x844`).
