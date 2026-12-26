"""
app.py — Step 3 of RAG: a chat interface anyone can use.

Run with:
    streamlit run app.py

On a fresh deployment (e.g. Streamlit Community Cloud) there is no vector
database yet, so the app builds one from DATA_DIR on first start.
"""

from __future__ import annotations

import streamlit as st

from config import (
    BOT_SUBTITLE,
    BOT_TITLE,
    CHAT_MODEL,
    COLLECTION_NAME,
    DEMO_MAX_QUESTIONS,
    DEMO_MODE,
    EXAMPLE_QUESTIONS,
)
from rag_engine import RAGEngine

st.set_page_config(page_title=BOT_TITLE, page_icon="💬", layout="wide")


# ---------------------------------------------------------------------------
# Load the engine once and cache it across reruns
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner=False)
def get_engine() -> RAGEngine:
    try:
        engine = RAGEngine()
        if engine.collection.count() > 0:
            return engine
    except RuntimeError as exc:
        # A missing API key cannot be fixed by ingesting — surface it as is.
        if "OPENAI_API_KEY" in str(exc):
            raise
    # No database (or an empty one): build it from the documents folder.
    from ingest import ingest_documents

    ingest_documents(log=lambda _msg: None)
    return RAGEngine()


def render_sources(sources: list[dict]) -> None:
    """Show the retrieved chunks behind an answer."""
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
    with st.spinner("Preparing the knowledge base..."):
        engine = get_engine()
except RuntimeError as exc:
    # Missing API key or no documents — both deserve the fix, not a traceback.
    st.error(str(exc))
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []
if "questions_asked" not in st.session_state:
    st.session_state.questions_asked = 0

# ---------------------------------------------------------------------------
# Sidebar — status + controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title(f"💬 {BOT_TITLE}")
    st.caption(BOT_SUBTITLE)

    if DEMO_MODE:
        st.info(
            "**This is a live demo.** The bot answers only from this business's "
            "documents and shows its sources. Ask something it doesn't cover "
            "and it will say so instead of guessing."
        )
        remaining = max(DEMO_MAX_QUESTIONS - st.session_state.questions_asked, 0)
        st.caption(f"Demo questions left: {remaining} of {DEMO_MAX_QUESTIONS}")
    else:
        count = engine.collection.count()
        st.metric("Chunks in knowledge base", count)
        st.caption(f"Collection: `{COLLECTION_NAME}` · Model: `{CHAT_MODEL}`")
        st.divider()
        st.markdown(
            "**How to add documents**\n\n"
            "1. Drop PDF / Word / TXT / MD files into the documents folder\n"
            "2. Run `python ingest.py`\n"
            "3. Refresh this page"
        )

    if st.button("🗑️ Clear chat history", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# ---------------------------------------------------------------------------
# Chat history
# ---------------------------------------------------------------------------
st.title(BOT_TITLE)

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        render_sources(msg.get("sources") or [])

# One-click example questions, shown until the conversation starts.
clicked = None
if not st.session_state.messages and EXAMPLE_QUESTIONS:
    st.caption("Try one of these:")
    cols = st.columns(min(len(EXAMPLE_QUESTIONS), 3))
    for i, question in enumerate(EXAMPLE_QUESTIONS):
        if cols[i % len(cols)].button(question, key=f"example-{i}"):
            clicked = question

# ---------------------------------------------------------------------------
# Handle a new question
# ---------------------------------------------------------------------------
limit_reached = DEMO_MODE and st.session_state.questions_asked >= DEMO_MAX_QUESTIONS
typed = st.chat_input(
    "Demo limit reached — thanks for trying it!" if limit_reached
    else "Ask a question...",
    disabled=limit_reached,
)
prompt = clicked or typed

if prompt and not limit_reached:
    st.session_state.questions_asked += 1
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
    # Re-render so the example buttons disappear and the demo counter and
    # limit (drawn earlier in the script) reflect the question just asked.
    st.rerun()
