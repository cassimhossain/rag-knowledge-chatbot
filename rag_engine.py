"""
rag_engine.py — Step 2 of RAG: retrieve relevant chunks and generate answers.

This module is deliberately independent of the UI, which means:
  * you can test it from the terminal (python rag_engine.py "your question")
  * you can swap Streamlit for FastAPI later without touching this file
"""

from __future__ import annotations

import sys

import chromadb
from openai import OpenAI

from config import (
    CHAT_MODEL,
    COLLECTION_NAME,
    DB_DIR,
    EMBEDDING_MODEL,
    MIN_SIMILARITY,
    TOP_K,
    require_api_key,
)

NO_ANSWER = "I could not find this in the knowledge base."

SYSTEM_PROMPT = f"""You are a precise internal knowledge assistant for a company.

Rules you must always follow:
1. Answer ONLY using the information inside the CONTEXT block below.
2. If the context does not contain the answer, say exactly:
   "{NO_ANSWER}" — then suggest what \
document might help. Never invent an answer.
3. Cite the source file name in brackets after each fact, e.g. [handbook.pdf].
4. Keep answers concise and structured. Use short paragraphs.
5. If the question is ambiguous, answer the most likely meaning and say \
what you assumed.
"""


def format_results(results: dict, min_similarity: float = MIN_SIMILARITY) -> list[dict]:
    """
    Turn a raw ChromaDB query response into a flat list of chunk dicts.

    Kept separate from RAGEngine so it can be unit-tested without touching the
    network or a real database. Chunks scoring below `min_similarity` are
    dropped: a weak match is worse than no match, because it invites the model
    to answer from loosely-related text.
    """
    documents = (results.get("documents") or [[]])[0]
    metadatas = (results.get("metadatas") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]

    chunks = []
    for doc, meta, dist in zip(documents, metadatas, distances):
        # cosine distance -> similarity score (1.0 = identical)
        score = round(1 - dist, 3)
        if score < min_similarity:
            continue
        meta = meta or {}
        chunks.append(
            {
                "text": doc,
                "source": meta.get("source", "unknown"),
                "chunk_index": meta.get("chunk_index", -1),
                "score": score,
            }
        )
    return chunks


class RAGEngine:
    """Wraps retrieval (ChromaDB) and generation (OpenAI) in one object."""

    def __init__(self) -> None:
        self.openai = OpenAI(api_key=require_api_key())
        chroma_client = chromadb.PersistentClient(path=str(DB_DIR))
        try:
            self.collection = chroma_client.get_collection(COLLECTION_NAME)
        except Exception as exc:
            raise RuntimeError(
                "Vector database not found. Run `python ingest.py` first."
            ) from exc

    # ------------------------------------------------------------------
    # RETRIEVE
    # ------------------------------------------------------------------
    def retrieve(self, query: str, k: int = TOP_K) -> list[dict]:
        """Embed the query and return the k most similar chunks."""
        query_vector = (
            self.openai.embeddings.create(model=EMBEDDING_MODEL, input=[query])
            .data[0]
            .embedding
        )
        results = self.collection.query(
            query_embeddings=[query_vector],
            n_results=k,
            include=["documents", "metadatas", "distances"],
        )
        return format_results(results)

    # ------------------------------------------------------------------
    # GENERATE
    # ------------------------------------------------------------------
    def answer(self, query: str, history: list[dict] | None = None) -> dict:
        """
        Full RAG round-trip: retrieve chunks, build the prompt, call the LLM.

        `history` is an optional list of previous {"role", "content"} messages
        so follow-up questions keep their conversational context.
        Returns {"answer": str, "sources": list[dict]}.
        """
        chunks = self.retrieve(query)

        # Nothing relevant matched. Answer directly instead of paying for a
        # generation call whose only honest output is "I don't know".
        if not chunks:
            return {
                "answer": (
                    f"{NO_ANSWER}\n\nTry rephrasing the question, or add a "
                    "document covering this topic to `data/documents/` and "
                    "run `python ingest.py`."
                ),
                "sources": [],
            }

        context = "\n\n---\n\n".join(
            f"[Source: {c['source']} | chunk {c['chunk_index']}]\n{c['text']}"
            for c in chunks
        )

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        if history:
            messages.extend(history[-6:])  # keep the last 3 exchanges
        messages.append(
            {
                "role": "user",
                "content": f"CONTEXT:\n{context}\n\nQUESTION: {query}",
            }
        )

        response = self.openai.chat.completions.create(
            model=CHAT_MODEL,
            messages=messages,
            temperature=0.2,  # low temperature = factual, repeatable answers
        )

        return {
            "answer": response.choices[0].message.content,
            "sources": chunks,
        }


# ---------------------------------------------------------------------------
# Terminal test mode:  python rag_engine.py "What is the leave policy?"
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "What topics does the knowledge base cover?"
    engine = RAGEngine()
    result = engine.answer(question)

    print("\nANSWER\n" + "=" * 50)
    print(result["answer"])
    print("\nSOURCES\n" + "=" * 50)
    for s in result["sources"]:
        print(f"  {s['source']} (chunk {s['chunk_index']}, score {s['score']})")
