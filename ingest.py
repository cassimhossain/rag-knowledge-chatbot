"""
ingest.py — Step 1 of RAG: turn documents into searchable vectors.

Pipeline:  load files  ->  split into chunks  ->  embed chunks  ->  store in ChromaDB

Run it every time you add or change files in data/documents/:

    python ingest.py            # add/update documents
    python ingest.py --reset    # wipe the database and re-ingest everything
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import chromadb
from openai import OpenAI
from pypdf import PdfReader

from config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    COLLECTION_NAME,
    DATA_DIR,
    DB_DIR,
    EMBEDDING_MODEL,
    require_api_key,
)

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}


# ---------------------------------------------------------------------------
# 1. LOAD — read raw text out of each file
# ---------------------------------------------------------------------------
def load_text(path: Path) -> str:
    """Extract plain text from a single file."""
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages)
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


# ---------------------------------------------------------------------------
# 3. EMBED — convert chunks into vectors with OpenAI
# ---------------------------------------------------------------------------
def embed_texts(client: OpenAI, texts: list[str]) -> list[list[float]]:
    """Embed a list of strings. Batches of 100 keep requests well under limits."""
    vectors = []
    for i in range(0, len(texts), 100):
        batch = texts[i : i + 100]
        response = client.embeddings.create(model=EMBEDDING_MODEL, input=batch)
        vectors.extend(item.embedding for item in response.data)
    return vectors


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
def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest documents into ChromaDB")
    parser.add_argument(
        "--reset", action="store_true", help="Delete the collection and start fresh"
    )
    args = parser.parse_args()

    files = sorted(
        p for p in DATA_DIR.glob("**/*") if p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    if not files:
        sys.exit(
            f"No documents found in {DATA_DIR}.\n"
            "Add at least one .pdf, .txt, or .md file and run again."
        )

    openai_client = OpenAI(api_key=require_api_key())
    chroma_client = chromadb.PersistentClient(path=str(DB_DIR))

    if args.reset:
        try:
            chroma_client.delete_collection(COLLECTION_NAME)
            print("Existing collection deleted.")
        except Exception:
            pass  # collection did not exist yet — that is fine

    collection = chroma_client.get_or_create_collection(
        name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
    )

    total_chunks = 0
    for path in files:
        print(f"Processing {path.name} ...")
        text = load_text(path)
        if not text.strip():
            print(f"  WARNING: no text extracted from {path.name} — skipping "
                  "(scanned PDFs need OCR first).")
            continue

        chunks = chunk_text(text)
        if not chunks:
            print(f"  WARNING: {path.name} produced no chunks — skipping.")
            continue

        embeddings = embed_texts(openai_client, chunks)

        # Drop this file's previous chunks before writing the new ones. Upsert
        # alone is not enough: if an edited document now produces 8 chunks
        # where it used to produce 12, chunks 8-11 would survive as orphans and
        # keep being retrieved as answers from text that no longer exists.
        collection.delete(where={"source": path.name})

        ids = [f"{path.name}-{i}" for i in range(len(chunks))]
        metadatas = [
            {"source": path.name, "chunk_index": i} for i in range(len(chunks))
        ]

        collection.upsert(
            ids=ids, documents=chunks, embeddings=embeddings, metadatas=metadatas
        )
        total_chunks += len(chunks)
        print(f"  Stored {len(chunks)} chunks.")

    removed = prune_deleted_sources(collection, {p.name for p in files})
    for name in removed:
        print(f"Removed chunks for deleted file: {name}")

    print("-" * 50)
    print(f"Done. {len(files)} file(s), {total_chunks} chunks in collection "
          f"'{COLLECTION_NAME}'.")
    print(f"Database location: {DB_DIR}")


if __name__ == "__main__":
    main()
