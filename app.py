"""
app.py — Step 3 of RAG: a chat interface anyone can use.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from config import CHAT_MODEL, COLLECTION_NAME
from rag_engine import RAGEngine

st.set_page_config(page_title="Knowledge Base Chatbot", page_icon="📚", layout="wide")


# ---------------------------------------------------------------------------
# Load the engine once and cache it across reruns
# ---------------------------------------------------------------------------
@st.cache_resource
def get_engine() -> RAGEngine:
    return RAGEngine()


def render_sources(sources: list[dict]) -> None:
    """Show the retrieved chunks behind an answer, newest UI convention: expander."""
    if not sources:
        return
    with st.expander(f"📎 Sources used ({len(sources)})"):
        for s in sources:
            st.markdown(
                f"**{s['source']}** — chunk {s['chunk_index']} "
                f"(similarity {s['score']})"
            )
            st.caption(s["text"][:400] + ("..." if len(s["text"]) > 400 else ""))


try:
    engine = get_engine()
except RuntimeError as exc:
    # Missing API key or missing vector database — both are recoverable and
    # both deserve the fix, not a stack trace.
    st.error(str(exc))
    st.stop()

# ---------------------------------------------------------------------------
# Sidebar — status + controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("📚 Knowledge Chatbot")
    st.caption("Ask questions about your documents. Answers include sources.")

    count = engine.collection.count()
    st.metric("Chunks in knowledge base", count)
    st.caption(f"Collection: `{COLLECTION_NAME}` · Model: `{CHAT_MODEL}`")

    if count == 0:
        st.warning("The knowledge base is empty. Add documents and run `python ingest.py`.")

    st.divider()
    st.markdown(
        "**How to add documents**\n\n"
        "1. Drop PDF / TXT / MD files into `data/documents/`\n"
        "2. Run `python ingest.py`\n"
        "3. Refresh this page"
    )

    if st.button("🗑️ Clear chat history", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# ---------------------------------------------------------------------------
# Chat history stored in session state
# ---------------------------------------------------------------------------
if "messages" not in st.session_state:
    st.session_state.messages = []

st.title("Ask your documents anything")

# Replay previous messages so the conversation persists across reruns
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        render_sources(msg.get("sources") or [])

# ---------------------------------------------------------------------------
# Handle a new question
# ---------------------------------------------------------------------------
if prompt := st.chat_input("e.g. What is our refund policy?"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Searching the knowledge base..."):
            history = [
                {"role": m["role"], "content": m["content"]}
                for m in st.session_state.messages[:-1]
            ]
            try:
                result = engine.answer(prompt, history=history)
            except Exception as exc:  # network, auth, rate limit, quota
                # Keep the chat usable: report the failure in place and drop the
                # unanswered question so the history never ends on a dead turn.
                st.error(f"The request failed: {exc}")
                st.session_state.messages.pop()
                st.stop()

        st.markdown(result["answer"])
        render_sources(result["sources"])

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": result["answer"],
            "sources": result["sources"],
        }
    )
