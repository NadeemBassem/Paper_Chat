import logging
import threading
import uuid
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Literal
from .config import Settings
from .providers import Provider
from .rag import Rag
from .storage import Store

log = logging.getLogger(__name__)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1,max_length=4000)
    mode: Literal["general","documents"] = "documents"
    document_ids: list[str] = Field(default_factory=list,max_length=20)

def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(settings.data_dir / "chat.sqlite3")
    provider = Provider(settings)
    rag = Rag(settings, provider, store)
    # Serialize mutations for the local single-process demo (also keeps turns ordered).
    lock = threading.Lock()
    app = FastAPI(title="PaperChat API", version="0.1.0")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["GET","POST","DELETE"], allow_headers=["Content-Type"])
    app.state.rag, app.state.store = rag, store

    def check(session_id):
        if not store.session_exists(session_id):
            raise HTTPException(404,"Session not found. Start a new conversation.")

    @app.get("/api/health")
    def health():
        return {"status":"ok","provider":settings.provider,"real_llm":not provider.fixture}

    @app.post("/api/sessions",status_code=201)
    def new_session():
        session_id = str(uuid.uuid4())
        with store.connect() as db:
            db.execute("INSERT INTO sessions VALUES(?)",(session_id,))
        return {"session_id":session_id}

    @app.get("/api/sessions/{session_id}")
    def get_session(session_id: str):
        check(session_id)
        return {"documents":store.documents(session_id),"messages":store.history(session_id)}

    @app.post("/api/sessions/{session_id}/documents",status_code=201)
    def upload(session_id: str, file: UploadFile = File(...)):
        check(session_id)
        if not (file.filename or "").lower().endswith(".pdf"):
            raise HTTPException(415,"Only PDF files are supported.")
        raw = file.file.read(settings.max_upload_bytes+1)
        file.file.close()
        if len(raw) > settings.max_upload_bytes:
            raise HTTPException(413,"File exceeds the 10 MB demo limit.")
        if not raw.startswith(b"%PDF-"):
            raise HTTPException(415,"File does not have a valid PDF signature.")
        try:
            with lock:
                if len(store.documents(session_id)) >= 20:
                    raise HTTPException(413,"Maximum 20 documents per session.")
                return rag.ingest(session_id,file.filename,raw)
        except HTTPException:
            raise
        except Exception as exc:
            log.warning("Upload failed (%s)",type(exc).__name__)
            raise HTTPException(502,"Could not index the PDF. Check the model configuration and try again.") from exc

    @app.post("/api/sessions/{session_id}/chat")
    def chat(session_id: str, request: ChatRequest):
        check(session_id)
        question = request.message.strip()
        if not question:
            raise HTTPException(422,"Message cannot be blank.")
        try:
            with lock:
                return rag.chat(session_id,question,request.mode,request.document_ids)
        except HTTPException:
            raise
        except Exception as exc:
            log.warning("Chat failed (%s)",type(exc).__name__)
            raise HTTPException(502,"The model service did not respond. Check its configuration or retry shortly.") from exc

    @app.delete("/api/sessions/{session_id}",status_code=204)
    def delete_session(session_id: str):
        check(session_id)
        with lock:
            rag.collection.delete(where={"session_id":session_id})
            with store.connect() as db:
                for table in ("messages","documents"):
                    db.execute(f"DELETE FROM {table} WHERE session_id=?",(session_id,))
                db.execute("DELETE FROM sessions WHERE id=?",(session_id,))
    return app
