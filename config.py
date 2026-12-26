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
# API keys + providers
# ---------------------------------------------------------------------------
# Read but do NOT validate here. Importing a config module should never raise,
# otherwise `import config` blows up with a raw traceback before the app has a
# chance to show a friendly message. Callers use require_api_key() instead.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# The chat model can be any OpenAI-compatible API: OpenAI itself, or Groq,
# OpenRouter, Together, a local Ollama... Set LLM_BASE_URL + LLM_API_KEY to
# switch. Groq's free tier is enough to run a public demo at no cost:
#   LLM_BASE_URL=https://api.groq.com/openai/v1
#   LLM_API_KEY=gsk_...
#   CHAT_MODEL=llama-3.3-70b-versatile
LLM_BASE_URL = os.getenv("LLM_BASE_URL") or None
LLM_API_KEY = os.getenv("LLM_API_KEY") or OPENAI_API_KEY

MISSING_KEY_MESSAGE = (
    "No API key is set for the chat model.\n\n"
    "Copy .env.example to .env and paste a key inside it:\n"
    "    cp .env.example .env\n\n"
    "OpenAI: set OPENAI_API_KEY (https://platform.openai.com/api-keys)\n"
    "Free option: set LLM_API_KEY, LLM_BASE_URL and CHAT_MODEL for Groq "
    "(https://console.groq.com/keys)\n"
    "Never hard-code the key in Python files."
)


def require_api_key() -> str:
    """Return the chat-model API key, or raise a RuntimeError explaining the fix."""
    key = LLM_API_KEY or OPENAI_API_KEY
    if not key:
        raise RuntimeError(MISSING_KEY_MESSAGE)
    return key


def require_openai_key() -> str:
    """OpenAI embeddings always need a real OpenAI key, whatever the chat model."""
    if not OPENAI_API_KEY:
        raise RuntimeError(
            "EMBEDDING_PROVIDER=openai needs OPENAI_API_KEY.\n"
            "Set it in .env, or use EMBEDDING_PROVIDER=local for free local embeddings."
        )
    return OPENAI_API_KEY


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
# gpt-4o-mini is fast and very cheap — perfect while building and testing.
CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")

# Embeddings turn text into vectors for search.
#   openai: text-embedding-3-small, best quality, costs ~$0.01 per 100 pages
#   local:  all-MiniLM-L6-v2 running on the server itself, free, no key needed
# Defaults to openai when an OpenAI key is present, otherwise local.
EMBEDDING_PROVIDER = os.getenv(
    "EMBEDDING_PROVIDER", "openai" if OPENAI_API_KEY else "local"
).lower()
if EMBEDDING_PROVIDER not in {"openai", "local"}:
    raise ValueError("EMBEDDING_PROVIDER must be 'openai' or 'local'")

# IMPORTANT: embeddings from different models are not comparable. The index
# remembers which model built it and is rebuilt automatically if this changes.
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "text-embedding-3-small" if EMBEDDING_PROVIDER == "openai" else "all-MiniLM-L6-v2",
)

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
# The two embedding models score on different scales, so each has its own default.
MIN_SIMILARITY = float(
    os.getenv("MIN_SIMILARITY", "0.15" if EMBEDDING_PROVIDER == "openai" else "0.25")
)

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

# Who the bot speaks for. Used in the system prompt and the widget greeting.
BUSINESS_NAME = os.getenv("BUSINESS_NAME", "our company")
GREETING = os.getenv(
    "GREETING", f"Hi! I can answer questions about {BUSINESS_NAME}. What would you like to know?"
)
# Inline [file.md] citations suit internal tools; customer-facing bots usually
# show sources below the answer instead.
CITE_INLINE = os.getenv("CITE_INLINE", "true").lower() in {"1", "true", "yes"}

# DEMO_MODE hides the developer instructions and caps questions per visitor,
# so a public demo link cannot run up your API bill.
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() in {"1", "true", "yes"}
DEMO_MAX_QUESTIONS = int(os.getenv("DEMO_MAX_QUESTIONS", "15"))

# ---------------------------------------------------------------------------
# Web server (server.py): widget, admin page, limits
# ---------------------------------------------------------------------------
# Password for /admin (upload documents, see usage). Unset = admin disabled.
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD") or None
# Questions allowed per visitor IP per day, and for the whole bot per day.
# The daily cap is the real guard against a big bill; per-IP is a courtesy.
MAX_QUESTIONS_PER_IP = int(os.getenv("MAX_QUESTIONS_PER_IP", "30"))
DAILY_QUESTION_CAP = int(os.getenv("DAILY_QUESTION_CAP", "1000"))
MAX_QUESTION_CHARS = int(os.getenv("MAX_QUESTION_CHARS", "1000"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
# Where the demo page's "Get one for your business" button points: your
# Fiverr gig or Upwork profile.
CONTACT_URL = os.getenv(
    "CONTACT_URL", "https://github.com/cassimhossain/rag-knowledge-chatbot"
)
# Websites allowed to embed the widget, comma-separated. "*" = any site.
ALLOWED_ORIGINS = [
    o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()
]
# Question log for the admin usage report (SQLite file).
ANALYTICS_DB = BASE_DIR / os.getenv("ANALYTICS_DB", "analytics.sqlite3")

if CHUNK_OVERLAP >= CHUNK_SIZE:
    raise ValueError(
        f"CHUNK_OVERLAP ({CHUNK_OVERLAP}) must be smaller than "
        f"CHUNK_SIZE ({CHUNK_SIZE}), otherwise chunking never advances."
    )
