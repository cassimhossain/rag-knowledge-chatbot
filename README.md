# 📚 Internal Knowledge Chatbot (RAG)

[![CI](https://github.com/cassimhossain/rag-knowledge-chatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/cassimhossain/rag-knowledge-chatbot/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Chat with your company documents. Drop in PDFs, Word documents, text, or markdown files and ask
questions in plain English — the bot answers **only from your documents** and
cites its sources, so it never makes things up.

Built with **Python · OpenAI · ChromaDB · Streamlit** — no LangChain, no hidden
abstractions. Every step of the RAG pipeline is about 400 lines you can read.

## 🎬 Live demo

**BrightNest Home customer-support bot:** *(add your Streamlit link here once deployed)*

A fictional online store's support assistant. Ask about shipping, returns,
payment methods or product care, and it answers from the store's support guide
with sources. Ask something the guide doesn't cover and it says so instead of guessing.

### Run the demo yourself

```bash
DOCUMENTS_DIR=data/demo DB_DIR=db-demo DEMO_MODE=true \
BOT_TITLE="BrightNest Home Support" \
BOT_SUBTITLE="24/7 answers about orders, shipping and returns" \
EXAMPLE_QUESTIONS="How long does shipping take?|Can I return bedding?|How do I care for cast iron?" \
make run
```

The vector database is built automatically on first start, so a fresh
deployment needs no separate ingest step.

### Deploy it free on Streamlit Community Cloud

1. Sign in at share.streamlit.io with GitHub and choose **Create app**.
2. Pick this repo, branch `main`, main file `app.py`.
3. Under **Advanced settings → Secrets**, paste:

   ```toml
   OPENAI_API_KEY = "sk-..."
   DOCUMENTS_DIR = "data/demo"
   DB_DIR = "db-demo"
   DEMO_MODE = "true"
   DEMO_MAX_QUESTIONS = "15"
   BOT_TITLE = "BrightNest Home Support"
   BOT_SUBTITLE = "24/7 answers about orders, shipping and returns"
   EXAMPLE_QUESTIONS = "How long does shipping take?|Can I return bedding?|How do I care for cast iron?"
   ```

4. In your OpenAI dashboard, set a monthly **usage limit** (for example $5)
   before sharing the link publicly.

## ✨ Features

- **Multi-format ingestion** — PDF, Word (.docx, including tables), TXT, and Markdown files
- **Bounded chunking** — paragraph-aware splitting with overlap; `CHUNK_SIZE` is a
  hard ceiling, not an average, so no chunk ever silently doubles in size
- **Source citations** — every answer shows the file, chunk, and similarity score
- **Hallucination guard** — two layers: weak matches are filtered out before the
  model sees them, and the system prompt forbids answering outside the context
- **Zero-cost misses** — a question with no relevant match is answered without
  calling the LLM at all
- **Self-healing index** — re-ingesting an edited file removes its old chunks, and
  deleting a file removes it from the knowledge base
- **Conversation memory** — follow-up questions understand the chat history

## 🧠 How it works

```
 Documents (PDF/TXT/MD)
        │
        ▼
   ingest.py ──► split into overlapping chunks
        │        embed with text-embedding-3-small
        ▼
    ChromaDB  (persistent local vector store)
        ▲
        │  top-k cosine search, weak matches discarded
   rag_engine.py ──► builds a grounded prompt ──► GPT-4o-mini answers with citations
        ▲
        │
     app.py  (Streamlit chat UI)
```

## 🚀 Quick start

```bash
git clone git@github.com:cassimhossain/rag-knowledge-chatbot.git
cd rag-knowledge-chatbot
make setup
cp .env.example .env    # paste your OpenAI key inside
make ingest
make run
```

Prefer doing it by hand, or on Windows? The long form:

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then paste your OpenAI key inside .env
python ingest.py
streamlit run app.py
```

Then ask the sample handbook: *"What is the refund policy?"* or
*"How many annual leave days do employees get?"*

## 🧪 Development

```bash
make test     # run the test suite
make lint     # ruff
make help     # every available command
```

The tests never make a network call and never need an API key — chunking and
result formatting are pure functions, tested directly. CI runs them on Python
3.9, 3.11, and 3.12.

## 📁 Project structure

```
rag-knowledge-chatbot/
├── app.py                # Streamlit chat interface
├── rag_engine.py         # Retrieval + answer generation (UI-independent)
├── ingest.py             # Load → chunk → embed → store pipeline
├── config.py             # All settings in one place
├── tests/                # Pure-function tests, no API key required
├── docs/                 # Project write-up and build notes
├── requirements.txt
├── .env.example          # Template for your API key
└── data/documents/       # Put your PDFs / TXT / MD files here
```

## 🔧 Configuration

Every knob lives in `config.py` and can be overridden in `.env`:

| Setting | Default | What it does |
|---|---|---|
| `CHAT_MODEL` | `gpt-4o-mini` | LLM used for answers (switch to `gpt-4o` for demos) |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model — changing it requires `make reset` |
| `CHUNK_SIZE` | `1000` chars | Maximum size of each document chunk |
| `CHUNK_OVERLAP` | `200` chars | Overlap between neighbouring chunks |
| `TOP_K` | `4` | Chunks retrieved per question |
| `MIN_SIMILARITY` | `0.15` | Below this score a chunk is treated as irrelevant |
| `DOCUMENTS_DIR` | `data/documents` | Folder the bot learns from |
| `DB_DIR` | `db` | Where the vector database is stored |
| `BOT_TITLE` / `BOT_SUBTITLE` | generic | Rename the bot for each client |
| `EXAMPLE_QUESTIONS` | handbook questions | One-click questions, separated by `\|` |
| `DEMO_MODE` | `false` | Hides developer text and caps questions per visitor |
| `DEMO_MAX_QUESTIONS` | `15` | Question cap per visitor in demo mode |

Embeddings from different models are not comparable, so if you change
`EMBEDDING_MODEL` you must rebuild the index with `make reset`.

## 💰 Running costs

Both defaults are chosen to be almost free while you build:

- **Embedding** a 100-page PDF: roughly **$0.01** one time, with `text-embedding-3-small`
- **Answering** a question with `gpt-4o-mini`: a fraction of a cent

Re-ingesting only re-embeds the files you changed, so iterating is cheap.

## 🩺 Troubleshooting

| Symptom | Fix |
|---|---|
| `OPENAI_API_KEY is not set` | `cp .env.example .env` and paste your key |
| `Vector database not found` | Run `make ingest` first |
| Bot says it can't find anything | The document may not be ingested — check the chunk count in the sidebar |
| A scanned PDF ingests 0 chunks | It has no text layer; run OCR on it first |
| Answers quote a file you deleted | Run `make ingest` again to prune it from the index |

## 🔒 A note on privacy

Document text and questions are sent to OpenAI for embedding and answering.
The vector database stays local in `db/`. `data/documents/` and `.env` are
git-ignored, so client documents and your key never reach GitHub — verify with
`git status` before your first push.

## 💼 Real-world uses

- HR policy assistant for employees
- Customer-support agent trained on product docs
- Onboarding bot for new hires
- Internal SOP search for operations teams

## 📄 License

MIT — see [LICENSE](LICENSE).

## 👤 Author

**Qasim Mushtaq** — Mechanical Engineer · Robotics & AI Master's @ NUST · Building
AI automation tools for small tech teams.

Connect on [LinkedIn](https://linkedin.com/in/qasimushtaq) — I post a build like this every week.
