"""
ingest.py — Step 1 of RAG: turn documents into searchable vectors.

Pipeline:  load files  ->  split into chunks  ->  embed chunks  ->  store in ChromaDB

Run it every time you add or change files in data/documents/:

    python ingest.py            # add/update documents
    python ingest.py --reset    # wipe the database and re-ingest everything
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import threading
from pathlib import Path

import chromadb
from pypdf import PdfReader

from config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    COLLECTION_NAME,
    DATA_DIR,
    DB_DIR,
)
from providers import embedding_id, get_embedder

# The web server ingests while it is answering questions; one ingest at a time.
INGEST_LOCK = threading.Lock()

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".docx"}


# ---------------------------------------------------------------------------
# 1. LOAD — read raw text out of each file
# ---------------------------------------------------------------------------
def load_text(path: Path) -> str:
    """Extract plain text from a single file."""
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages)
    if path.suffix.lower() == ".docx":
        # Imported lazily so the tests and PDF-only setups never need it.
        from docx import Document

        doc = Document(str(path))
        parts = [p.text for p in doc.paragraphs]
        # Tables hold a lot of business content (price lists, FAQs), so read
        # each row as one line instead of silently dropping it.
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))
        return "\n\n".join(t for t in parts if t.strip())
    # .txt and .md files are already plain text
    return path.read_text(encoding="utf-8", errors="ignore")


# ---------------------------------------------------------------------------
# 2. CHUNK — split long text into overlapping pieces
# ---------------------------------------------------------------------------
SEPARATOR = "\n\n"


def _split_oversized(para: str, chunk_size: int, overlap: int) -> list[str]:
    """Hard-split a paragraph that is too long to ever fit in one chunk."""
    stride = chunk_size - overlap
    pieces = []
    start = 0
    while start < len(para):
        pieces.append(para[start : start + chunk_size])
        # Stop as soon as a piece reaches the end. Striding past this point
        # would emit a tail the previous piece already covers — a duplicate
        # that costs an embedding call and returns nothing new.
        if start + chunk_size >= len(para):
            break
        start += stride
    return pieces


def chunk_text(
    text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[str]:
    """
    Split text into chunks of at most `chunk_size` characters.

    We split on paragraph boundaries first so chunks stay coherent, and we
    repeat the last `overlap` characters of the previous chunk at the start of
    the next one, so ideas that straddle a boundary are never lost.

    The overlap prefix is trimmed when it would push a chunk over the limit,
    which keeps `chunk_size` a real ceiling rather than a suggestion.
    """
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    units: list[str] = []
    for para in (p.strip() for p in text.split(SEPARATOR)):
        if not para:
            continue
        if len(para) > chunk_size:
            units.extend(_split_oversized(para, chunk_size, overlap))
        else:
            units.append(para)

    chunks: list[str] = []
    current = ""

    for unit in units:
        candidate = f"{current}{SEPARATOR}{unit}" if current else unit
        if len(candidate) <= chunk_size:
            current = candidate
            continue

        chunks.append(current)
        # Start the next chunk with as much of the previous tail as still fits.
        keep = min(overlap, chunk_size - len(unit) - len(SEPARATOR))
        # `current[-0:]` is the whole string, so an explicit zero check is
        # required here rather than relying on the slice.
        prefix = current[-keep:] if keep > 0 else ""
        current = f"{prefix}{SEPARATOR}{unit}" if prefix else unit

    if current:
        chunks.append(current)

    return chunks


_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def split_sections(text: str) -> list[tuple[str, str]]:
    """
    Split Markdown into (heading path, body) pairs, e.g.
    ("BrightNest Support > Returns and Refunds", "Most items can be...").
    Text with no headings (most PDFs, Word files) comes back as one section.
    """
    sections: list[tuple[str, str]] = []
    path: list[str] = []
    body: list[str] = []

    def flush() -> None:
        content = "\n".join(body).strip()
        if content:
            sections.append((" > ".join(path), content))
        body.clear()

    for line in text.splitlines():
        match = _HEADING.match(line)
        if match:
            flush()
            level = len(match.group(1))
            path[:] = path[: level - 1] + [match.group(2)]
        else:
            body.append(line)
    flush()
    return sections


def chunk_document(
    text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[str]:
    """
    Chunk a whole document, section by section. Each chunk starts with its
    heading path, so a chunk about refunds is labelled as being about refunds
    even when the word never appears in it — a big lift for search quality.
    Chunks never exceed `chunk_size`.
    """
    chunks: list[str] = []
    for heading, body in split_sections(text):
        label = f"{heading[: chunk_size // 4]}\n\n" if heading else ""
        room = chunk_size - len(label)
        for piece in chunk_text(body, room, min(overlap, room // 2)):
            chunks.append(f"{label}{piece}")
    return chunks


# ---------------------------------------------------------------------------
# 3. EMBED — see providers.py (OpenAI or free local model)
# ---------------------------------------------------------------------------
def file_fingerprint(text: str) -> str:
    """Hash of a document's text plus the chunk settings that shape its chunks."""
    raw = f"{CHUNK_SIZE}:{CHUNK_OVERLAP}:{embedding_id()}\n{text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def open_collection(chroma_client, reset: bool = False, log=print):
    """
    Get the collection, rebuilding it if it was made with another embedding model.

    Vectors from different models live in different spaces (even different
    sizes), so mixing them gives garbage search results or a crash.
    """
    if not reset:
        try:
            existing = chroma_client.get_collection(COLLECTION_NAME)
            built_with = (existing.metadata or {}).get("embedding")
            if built_with and built_with != embedding_id():
                log(f"Index was built with {built_with}; rebuilding for {embedding_id()}.")
                reset = True
        except Exception:
            pass  # no collection yet
    if reset:
        try:
            chroma_client.delete_collection(COLLECTION_NAME)
            log("Existing collection deleted.")
        except Exception:
            pass  # collection did not exist yet — that is fine
    return chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine", "embedding": embedding_id()},
    )


def prune_deleted_sources(collection, current_files: set[str]) -> list[str]:
    """
    Remove chunks belonging to documents that no longer exist on disk.

    Without this, deleting a file from data/documents/ leaves its content
    searchable forever — the most surprising failure mode of a RAG system,
    because the file is visibly gone but the bot still quotes it.
    """
    stored = collection.get(include=["metadatas"])
    stored_sources = {
        (meta or {}).get("source") for meta in stored.get("metadatas") or []
    }
    stale = sorted(s for s in stored_sources if s and s not in current_files)
    for source in stale:
        collection.delete(where={"source": source})
    return stale


# ---------------------------------------------------------------------------
# 4. STORE — save vectors + text + metadata into ChromaDB
# ---------------------------------------------------------------------------
def find_documents() -> list[Path]:
    """Every supported file under DATA_DIR, in a stable order."""
    return sorted(
        p for p in DATA_DIR.glob("**/*") if p.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def ingest_documents(reset: bool = False, log=print) -> int:
    """
    Load, chunk, embed and store every document in DATA_DIR.

    Returns the number of chunks written. Raises RuntimeError when there is
    nothing to ingest, so callers (the CLI, or the app on first start in a
    fresh deployment) can show the message their own way.
    """
    files = find_documents()
    if not files:
        raise RuntimeError(
            f"No documents found in {DATA_DIR}.\n"
            "Add at least one .pdf, .docx, .txt, or .md file and run again."
        )

    with INGEST_LOCK:
        return _ingest(files, reset, log)


def _ingest(files: list[Path], reset: bool, log) -> int:
    embed = get_embedder()
    chroma_client = chromadb.PersistentClient(path=str(DB_DIR))
    collection = open_collection(chroma_client, reset=reset, log=log)

    total_chunks = 0
    for path in files:
        log(f"Processing {path.name} ...")
        text = load_text(path)
        if not text.strip():
            log(f"  WARNING: no text extracted from {path.name} — skipping "
                "(scanned PDFs need OCR first).")
            continue

        # Unchanged since the last ingest: keep its chunks, pay for nothing.
        fingerprint = file_fingerprint(text)
        stored = collection.get(where={"source": path.name}, include=["metadatas"])
        stored_meta = stored.get("metadatas") or []
        if stored_meta and all(
            (m or {}).get("fingerprint") == fingerprint for m in stored_meta
        ):
            total_chunks += len(stored_meta)
            log(f"  Unchanged — kept {len(stored_meta)} chunks.")
            continue

        chunks = chunk_document(text)
        if not chunks:
            log(f"  WARNING: {path.name} produced no chunks — skipping.")
            continue

        embeddings = embed(chunks)

        # Drop this file's previous chunks before writing the new ones. Upsert
        # alone is not enough: if an edited document now produces 8 chunks
        # where it used to produce 12, chunks 8-11 would survive as orphans and
        # keep being retrieved as answers from text that no longer exists.
        collection.delete(where={"source": path.name})

        ids = [f"{path.name}-{i}" for i in range(len(chunks))]
        metadatas = [
            {"source": path.name, "chunk_index": i, "fingerprint": fingerprint}
            for i in range(len(chunks))
        ]

        collection.upsert(
            ids=ids, documents=chunks, embeddings=embeddings, metadatas=metadatas
        )
        total_chunks += len(chunks)
        log(f"  Stored {len(chunks)} chunks.")

    removed = prune_deleted_sources(collection, {p.name for p in files})
    for name in removed:
        log(f"Removed chunks for deleted file: {name}")

    log("-" * 50)
    log(f"Done. {len(files)} file(s), {total_chunks} chunks in collection "
        f"'{COLLECTION_NAME}'.")
    log(f"Database location: {DB_DIR}")
    return total_chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest documents into ChromaDB")
    parser.add_argument(
        "--reset", action="store_true", help="Delete the collection and start fresh"
    )
    args = parser.parse_args()
    try:
        ingest_documents(reset=args.reset)
    except RuntimeError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
