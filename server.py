"""
server.py — The production web server: a chat API, an embeddable website
widget, a demo page, and an admin page for documents and usage.

Run locally:
    uvicorn server:app --reload --port 8000
then open http://localhost:8000 (demo page) and http://localhost:8000/admin.

Endpoints
    GET  /                      demo page with the chat widget
    GET  /widget.js             drop-in widget for any website
    GET  /admin                 admin page (needs ADMIN_PASSWORD)
    GET  /api/health            status of the knowledge base
    GET  /api/config            branding for the widget
    POST /api/chat              {"message", "history"} -> server-sent events
    GET  /api/admin/documents   list documents          (admin)
    POST /api/admin/documents   upload documents        (admin)
    DELETE /api/admin/documents/{name}                  (admin)
    POST /api/admin/reindex     rebuild the index       (admin)
    GET  /api/admin/stats       usage report            (admin)
"""

from __future__ import annotations

import json
import secrets
import threading
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

import config
from analytics import Analytics, hash_visitor
from ingest import SUPPORTED_EXTENSIONS, find_documents, ingest_documents
from rag_engine import RAGEngine

STATIC_DIR = Path(__file__).resolve().parent / "static"

@asynccontextmanager
async def lifespan(_app: FastAPI):
    threading.Thread(target=_load_engine, daemon=True).start()
    yield


app = FastAPI(
    title=f"{config.BOT_TITLE} API", docs_url="/api/docs", redoc_url=None, lifespan=lifespan
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

analytics = Analytics(config.ANALYTICS_DB)


# ---------------------------------------------------------------------------
# Engine state. Loaded in the background so the page is up immediately even
# while a fresh deployment builds its index (or if the API key is missing).
# ---------------------------------------------------------------------------
class _State:
    engine: RAGEngine | None = None
    error: str | None = None
    loading: bool = True
    lock = threading.Lock()


state = _State()


def _load_engine() -> None:
    try:
        engine = RAGEngine.load()
        with state.lock:
            state.engine, state.error = engine, None
    except Exception as exc:  # missing key, no documents, bad PDF...
        with state.lock:
            state.engine, state.error = None, str(exc)
    finally:
        state.loading = False


def _reindex() -> int:
    """Rebuild the index from the documents folder and reload the engine."""
    if find_documents():
        chunks = ingest_documents(log=lambda _msg: None)
    else:
        # Last document deleted: empty the index instead of failing.
        import chromadb

        from ingest import open_collection

        client = chromadb.PersistentClient(path=str(config.DB_DIR))
        open_collection(client, reset=True, log=lambda _msg: None)
        chunks = 0
    engine = RAGEngine()
    with state.lock:
        state.engine, state.error = engine, None
    return chunks


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def demo_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/widget.js", include_in_schema=False)
def widget_js() -> FileResponse:
    return FileResponse(STATIC_DIR / "widget.js", media_type="application/javascript")


@app.get("/admin", include_in_schema=False)
def admin_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "admin.html")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health() -> dict:
    engine = state.engine
    return {
        "status": "loading" if state.loading else ("ready" if engine else "error"),
        "error": state.error,
        "chunks": engine.collection.count() if engine else 0,
    }


@app.get("/api/config")
def widget_config() -> dict:
    return {
        "title": config.BOT_TITLE,
        "subtitle": config.BOT_SUBTITLE,
        "greeting": config.GREETING,
        "business": config.BUSINESS_NAME,
        "examples": config.EXAMPLE_QUESTIONS,
        "max_question_chars": config.MAX_QUESTION_CHARS,
        "contact_url": config.CONTACT_URL,
    }


class HistoryItem(BaseModel):
    role: str
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    history: list[HistoryItem] = Field(default_factory=list, max_length=20)


def client_ip(request: Request) -> str:
    # Behind a host's proxy (Hugging Face, Render...) the visitor's address is
    # the first entry of X-Forwarded-For. It can be spoofed, which is why the
    # daily cap for the whole bot is the real cost guard.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.post("/api/chat")
def chat(body: ChatRequest, request: Request) -> StreamingResponse:
    message = body.message.strip()
    if not message:
        raise HTTPException(400, "Please type a question.")
    if len(message) > config.MAX_QUESTION_CHARS:
        raise HTTPException(
            400, f"Please keep questions under {config.MAX_QUESTION_CHARS} characters."
        )

    engine = state.engine
    if engine is None:
        if state.loading:
            raise HTTPException(503, "The assistant is starting up. Try again in a moment.")
        raise HTTPException(503, "The assistant is not available right now.")

    visitor = hash_visitor(client_ip(request))
    if analytics.count_today() >= config.DAILY_QUESTION_CAP:
        raise HTTPException(429, "The assistant has reached today's limit. Please come back tomorrow.")
    if analytics.count_today(visitor) >= config.MAX_QUESTIONS_PER_IP:
        raise HTTPException(429, "You've reached today's question limit. Please come back tomorrow.")

    history = [h.model_dump() for h in body.history if h.role in {"user", "assistant"}]

    def events() -> Iterator[str]:
        top_source = None
        try:
            for event in engine.stream_answer(message, history=history):
                if event["type"] == "sources":
                    sources = event["sources"]
                    top_source = sources[0]["source"] if sources else None
                    event = {
                        "type": "sources",
                        # Send names only: chunk text stays on the server.
                        "sources": sorted({s["source"] for s in sources}),
                    }
                elif event["type"] == "done":
                    # Greetings cost nothing and are not questions: keep them
                    # out of the usage report and the daily limits.
                    if not event.get("small_talk"):
                        analytics.log(visitor, message, event["answered"], top_source)
                    event = {"type": "done", "answered": event["answered"]}
                yield _sse(event)
        except Exception:
            # Never leak API errors or keys to the browser.
            yield _sse({"type": "error", "message": "Sorry, something went wrong. Please try again."})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Admin API
# ---------------------------------------------------------------------------
def require_admin(authorization: Optional[str] = Header(default=None)) -> None:  # noqa: UP045
    if not config.ADMIN_PASSWORD:
        raise HTTPException(403, "Admin is disabled. Set ADMIN_PASSWORD to enable it.")
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not secrets.compare_digest(supplied.encode(), config.ADMIN_PASSWORD.encode()):
        raise HTTPException(401, "Wrong password.")


@app.get("/api/admin/documents", dependencies=[Depends(require_admin)])
def list_documents() -> dict:
    engine = state.engine
    counts: dict[str, int] = {}
    if engine:
        for meta in engine.collection.get(include=["metadatas"]).get("metadatas") or []:
            name = (meta or {}).get("source")
            if name:
                counts[name] = counts.get(name, 0) + 1
    docs = [
        {
            "name": p.name,
            "size_kb": round(p.stat().st_size / 1024, 1),
            "chunks": counts.get(p.name, 0),
        }
        for p in find_documents()
    ]
    return {"documents": docs, "status": health()}


def _safe_name(filename: str) -> str:
    name = Path(filename or "").name.strip()
    if not name or name.startswith("."):
        raise HTTPException(400, "Invalid file name.")
    if Path(name).suffix.lower() not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(400, f"{name}: unsupported type. Allowed: {allowed}")
    return name


@app.post("/api/admin/documents", dependencies=[Depends(require_admin)])
def upload_documents(files: list[UploadFile] = File(...)) -> dict:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    saved = []
    for upload in files:
        name = _safe_name(upload.filename)
        data = upload.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"{name} is larger than {config.MAX_UPLOAD_MB} MB.")
        (config.DATA_DIR / name).write_bytes(data)
        saved.append(name)
    chunks = _reindex()
    return {"saved": saved, "chunks": chunks}


@app.delete("/api/admin/documents/{name}", dependencies=[Depends(require_admin)])
def delete_document(name: str) -> dict:
    path = config.DATA_DIR / _safe_name(name)
    if not path.is_file():
        raise HTTPException(404, "No such document.")
    path.unlink()
    return {"deleted": path.name, "chunks": _reindex()}


@app.post("/api/admin/reindex", dependencies=[Depends(require_admin)])
def reindex() -> dict:
    return {"chunks": _reindex()}


@app.get("/api/admin/stats", dependencies=[Depends(require_admin)])
def stats(days: int = 30) -> dict:
    return analytics.summary(days=max(1, min(days, 365)))
