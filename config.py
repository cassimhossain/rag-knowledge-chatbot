"""
config.py — Central configuration for the RAG Knowledge Chatbot.

Every tunable setting lives here so you never hunt through code to change
a model name, a chunk size, or a folder path. Values can be overridden
with environment variables (loaded from a .env file).
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load variables from the .env file sitting next to this script
load_dotenv()

# ---------------------------------------------------------------------------
# API keys
# ---------------------------------------------------------------------------
# Read but do NOT validate here. Importing a config module should never raise,
# otherwise `import config` blows up with a raw traceback before the app has a
# chance to show a friendly message. Callers use require_api_key() instead.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

MISSING_KEY_MESSAGE = (
    "OPENAI_API_KEY is not set.\n\n"
    "Copy .env.example to .env and paste your key inside it:\n"
    "    cp .env.example .env\n\n"
    "Get a key at https://platform.openai.com/api-keys\n"
    "Never hard-code the key in Python files."
)


def require_api_key() -> str:
    """Return the API key, or raise a RuntimeError explaining how to set it."""
    if not OPENAI_API_KEY:
        raise RuntimeError(MISSING_KEY_MESSAGE)
    return OPENAI_API_KEY

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
# gpt-4o-mini is fast and very cheap — perfect while building and testing.
# Switch to "gpt-4o" for the client demo if you want maximum answer quality.
CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")

# text-embedding-3-small: 1536-dimension embeddings, extremely cheap.
# IMPORTANT: if you ever change this, delete the db/ folder and re-ingest,
# because embeddings from different models are not comparable.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
# Put your PDFs / Word / txt / md here. Override with DOCUMENTS_DIR, e.g.
# DOCUMENTS_DIR=data/demo to serve the BrightNest customer-support demo.
DATA_DIR = BASE_DIR / os.getenv("DOCUMENTS_DIR", "data/documents")
DB_DIR = BASE_DIR / os.getenv("DB_DIR", "db")  # ChromaDB persists here

# ---------------------------------------------------------------------------
# Chunking + retrieval settings
# ---------------------------------------------------------------------------
COLLECTION_NAME = "knowledge_base"

CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))       # chars (~200-250 words)
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))  # chars repeated between chunks
TOP_K = int(os.getenv("TOP_K", "4"))                    # chunks retrieved per question

# Chunks below this similarity are treated as irrelevant and dropped, so a
# question with no good match produces "not in the knowledge base" instead of
# an answer built from the four least-bad chunks in the database.
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY", "0.15"))

# ---------------------------------------------------------------------------
# Branding + public demo settings
# ---------------------------------------------------------------------------
# Rename the bot for each client without touching code.
BOT_TITLE = os.getenv("BOT_TITLE", "Knowledge Chatbot")
BOT_SUBTITLE = os.getenv(
    "BOT_SUBTITLE", "Ask questions about your documents. Answers include sources."
)

# Example questions shown as one-click buttons, separated by "|".
EXAMPLE_QUESTIONS = [
    q.strip()
    for q in os.getenv(
        "EXAMPLE_QUESTIONS",
        "What is the refund policy?|How many annual leave days do employees get?",
    ).split("|")
    if q.strip()
]

# DEMO_MODE hides the developer instructions and caps questions per visitor,
# so a public demo link cannot run up your OpenAI bill.
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() in {"1", "true", "yes"}
DEMO_MAX_QUESTIONS = int(os.getenv("DEMO_MAX_QUESTIONS", "15"))

if CHUNK_OVERLAP >= CHUNK_SIZE:
    raise ValueError(
        f"CHUNK_OVERLAP ({CHUNK_OVERLAP}) must be smaller than "
        f"CHUNK_SIZE ({CHUNK_SIZE}), otherwise chunking never advances."
    )
