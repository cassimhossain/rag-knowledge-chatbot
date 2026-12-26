"""
providers.py — The two outside services a RAG bot needs, behind one interface.

* An embedder turns text into vectors (OpenAI, or a free local model).
* A chat client writes the answer (any OpenAI-compatible API).

Everything else in the project talks to these functions, so switching from
OpenAI to a free setup (local embeddings + Groq) is a .env change, not a
code change.
"""

from __future__ import annotations

from collections.abc import Callable

from config import (
    EMBEDDING_MODEL,
    EMBEDDING_PROVIDER,
    LLM_BASE_URL,
    require_api_key,
    require_openai_key,
)

Embedder = Callable[[list[str]], list[list[float]]]


def embedding_id() -> str:
    """A stable name for the embedding setup, stored with the index."""
    return f"{EMBEDDING_PROVIDER}:{EMBEDDING_MODEL}"


def get_embedder() -> Embedder:
    """Return a function that embeds a list of strings."""
    if EMBEDDING_PROVIDER == "openai":
        from openai import OpenAI

        client = OpenAI(api_key=require_openai_key())

        def embed_openai(texts: list[str]) -> list[list[float]]:
            vectors: list[list[float]] = []
            # Batches of 100 keep each request well under the API limits.
            for i in range(0, len(texts), 100):
                response = client.embeddings.create(
                    model=EMBEDDING_MODEL, input=texts[i : i + 100]
                )
                vectors.extend(item.embedding for item in response.data)
            return vectors

        return embed_openai

    # Local: ChromaDB ships all-MiniLM-L6-v2 as an ONNX model (~80 MB, fetched
    # once on first use). It runs on CPU, costs nothing and needs no key.
    from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

    model = DefaultEmbeddingFunction()

    def embed_local(texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in vec] for vec in model(texts)]

    return embed_local


def get_chat_client():
    """An OpenAI SDK client pointed at whichever chat API is configured."""
    from openai import OpenAI

    return OpenAI(api_key=require_api_key(), base_url=LLM_BASE_URL)
