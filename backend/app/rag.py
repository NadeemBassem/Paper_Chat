import hashlib
import io
import re
import uuid
from pathlib import Path
import chromadb
from fastapi import HTTPException
from pypdf import PdfReader
from .providers import ABSTAIN, Provider
from .storage import Store


def split_text(text: str, size: int = 1200, overlap: int = 200) -> list[str]:
    """Character-based baseline, within each page so citations remain exact."""
    if size <= overlap or overlap < 0:
        raise ValueError("size must be greater than overlap")
    text = re.sub(r"\s+", " ", text).strip()
    return [text[i:i+size] for i in range(0, len(text), size-overlap) if text[i:i+size].strip()]

# Arabic PDFs that store shaped glyphs (Presentation Forms) usually keep text in visual order.
# Extractors then return multi-digit numbers reversed, e.g. 21 becomes 12. Letters are fine,
# digits are not, so answers that depend on such numbers are withheld instead of risked.
VISUAL_ARABIC = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")
MULTI_DIGIT = re.compile(r"[0-9\u0660-\u0669\u06F0-\u06F9]{2,}")
NUMBER_UNSAFE = ("The matching passage comes from an Arabic PDF whose text order is unreliable for numbers, "
                 "so I can't state the figure with confidence. Please read it directly on the cited page.")

def unreliable_numbers(text: str) -> bool:
    return bool(VISUAL_ARABIC.search(text) and MULTI_DIGIT.search(text))

class Rag:
    def __init__(self, settings, provider: Provider, store: Store):
        self.settings, self.provider, self.store = settings, provider, store
        self.client = chromadb.PersistentClient(path=str(settings.data_dir / "vectors"))
        # Embedding identity gets a separate collection. Do not mix incompatible vectors.
        identity = f"{settings.provider}:{provider.embedding_model if not provider.fixture else 'hash256-v1'}"
        name = "chunks-" + hashlib.sha256(identity.encode()).hexdigest()[:16]
        self.collection = self.client.get_or_create_collection(
            name=name, embedding_function=None, configuration={"hnsw": {"space": "cosine"}})

    def ingest(self, session_id: str, filename: str, raw: bytes) -> dict:
        digest = hashlib.sha256(raw).hexdigest()
        with self.store.connect() as db:
            duplicate = db.execute("SELECT id,filename,pages,chunks FROM documents WHERE session_id=? AND digest=?", (session_id, digest)).fetchone()
            if duplicate:
                return {**dict(duplicate), "duplicate": True}
        try:
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                raise HTTPException(422, "Encrypted PDFs are not supported. Upload an unlocked copy.")
            pages = len(reader.pages)
            if pages > self.settings.max_pages:
                raise HTTPException(413, "PDF exceeds the page limit.")
            chunks = []
            for page_num, page in enumerate(reader.pages, 1):
                text = page.extract_text() or ""
                chunks.extend((page_num, chunk) for chunk in split_text(text))
                if len(chunks) > self.settings.max_chunks:
                    raise HTTPException(413, "PDF contains too much text for this demo.")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(422, "Cannot parse this PDF. Check that it is a valid, readable file.") from exc
        if not chunks:
            raise HTTPException(422, "No readable text found. Scanned/image PDFs need OCR, which this demo does not include.")
        doc_id = str(uuid.uuid4())
        safe_name = Path(filename.replace("\\", "/")).name[:180] or "document.pdf"
        # Generate all embeddings before storing any chunks to avoid partially indexed uploads.
        vectors = []
        for start in range(0, len(chunks), 32):
            vectors.extend(self.provider.embed([text for _, text in chunks[start:start+32]]))
        try:
            self.collection.add(
                ids=[f"{doc_id}:{i}" for i in range(len(chunks))], embeddings=vectors,
                documents=[text for _, text in chunks],
                metadatas=[{"session_id":session_id, "document_id":doc_id, "filename":safe_name, "page":page} for page, _ in chunks])
            with self.store.connect() as db:
                db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (doc_id,session_id,safe_name,pages,len(chunks),digest))
        except Exception:
            self.collection.delete(where={"document_id":doc_id})
            raise
        return {"id":doc_id,"filename":safe_name,"pages":pages,"chunks":len(chunks),"duplicate":False}

    def retrieve(self, session_id, question, document_ids):
        result = self.collection.query(
            query_embeddings=self.provider.embed([question], purpose="query"), n_results=5,
            where={"$and":[{"session_id":session_id},{"document_id":{"$in":document_ids}}]},
            include=["documents","metadatas","distances"])
        sources = []
        for text, meta, distance in zip(result["documents"][0], result["metadatas"][0], result["distances"][0]):
            if distance <= self.settings.max_distance:
                sources.append({"id":f"S{len(sources)+1}", "document_id":meta["document_id"],
                    "filename":meta["filename"], "page":meta["page"], "excerpt":text, "distance":round(distance,4)})
        return sources

    def chat(self, session_id, question, mode, document_ids):
        history = [{"role":m["role"],"content":m["content"]} for m in self.store.history(session_id) if m["mode"] == mode]
        sources = None
        if mode == "documents":
            available = {d["id"] for d in self.store.documents(session_id)}
            selected = document_ids or sorted(available)
            if not selected:
                raise HTTPException(409, "Upload a PDF first, or choose General chat.")
            if not set(selected).issubset(available):
                raise HTTPException(404, "A selected document is not in this session.")
            query = self.provider.rewrite(question, history)
            sources = self.retrieve(session_id, query, selected)
        answer = ABSTAIN if sources == [] else self.provider.answer(question, history, sources)
        used = []
        if sources:
            cited = set(re.findall(r"\[(S\d+)\]", answer))
            valid = {source["id"] for source in sources}
            # Citations must refer to real retrieved chunks. This does not prove semantic entailment.
            if not cited or not cited.issubset(valid):
                answer = ABSTAIN
            else:
                used = [source for source in sources if source["id"] in cited]
                if any(unreliable_numbers(source["excerpt"]) for source in used):
                    answer = NUMBER_UNSAFE + " " + " ".join(f"[{s['id']}]" for s in used)
        self.store.add_turn(session_id, question, answer, mode, used)
        return {"answer":answer,"sources":used,"mode":mode,"provider":self.provider.name}
