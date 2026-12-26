# 📚 Knowledge Chatbot (RAG): answers from your own documents

[![CI](https://github.com/cassimhossain/rag-knowledge-chatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/cassimhossain/rag-knowledge-chatbot/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

An AI assistant for a business's website or team. You give it PDFs, Word
files, FAQs or policies, and it answers questions **only from those
documents**, shows where each answer came from, and says so when it doesn't
know instead of making something up.

- **Website chat widget:** add it to any site (WordPress, Shopify, Wix or custom) with one line of code
- **Admin page:** the business owner uploads and removes documents with no code needed
- **Usage report:** questions asked, the answer rate, and the questions the documents don't cover yet
- **Runs free:** local embeddings plus Groq's free tier. You can switch to OpenAI with one setting

Built with **Python · FastAPI · ChromaDB · any OpenAI-compatible LLM**. There's no
LangChain and nothing hidden: every step of the pipeline is plain, tested code.

## 🎬 Live demo

**BrightNest Home**, a fictional store with a real support bot: *(add your live link here once deployed)*

Ask about shipping, returns, payments or product care. Ask something the
store's guide doesn't cover and it tells you so.

## ✨ Features

**Answer quality**
- **Grounded answers with sources:** weak matches are filtered out before the model sees them, and the prompt forbids outside knowledge
- **Section-aware chunking:** each chunk carries its heading path ("Returns > Bedding"), so search finds the right section even when the question uses other words
- **Follow-up questions work:** "what about Canada?" is searched together with the question before it
- **Replies in the user's language**, and greets people without calling the model at all
- **Prompt-injection guard:** text inside documents is treated as reference material, never as instructions

**Running it for a client**
- **Embeddable widget:** streams answers as they're written. It sits in a Shadow DOM, so the host site's CSS can't break it, and it works on mobile
- **Admin page** at `/admin`: password protected, with drag-and-drop upload for PDF, Word (.docx, including tables), TXT and Markdown
- **Cost guards:** a daily question limit per visitor and a daily cap for the whole bot
- **Smart re-indexing:** unchanged files are skipped, deleted files are removed, and the index rebuilds itself if you change embedding models
- **Privacy:** visitor IPs are never stored (only a salted hash, for the daily limit), and document text never reaches the browser

## 🧠 How it works

```
 Documents (PDF / DOCX / TXT / MD)
        │
        ▼
   ingest.py ──► split by section, then into overlapping chunks
        │        embed (local MiniLM, free, or OpenAI)
        ▼
    ChromaDB  (persistent local vector store)
        ▲
        │  top-k cosine search, weak matches discarded
   rag_engine.py ──► grounded prompt ──► LLM streams the answer
        ▲
        ├── server.py  (FastAPI: widget, demo page, /admin, usage stats)
        └── app.py     (Streamlit: quick internal tool)
```

## 🚀 Quick start (free, about 5 minutes)

1. Get a free API key at [console.groq.com/keys](https://console.groq.com/keys).
2. Set up the project:

```bash
git clone https://github.com/cassimhossain/rag-knowledge-chatbot.git
cd rag-knowledge-chatbot
make setup
cp .env.example .env
```

3. In `.env`, set:

```bash
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=gsk_your_key_here
CHAT_MODEL=llama-3.3-70b-versatile
EMBEDDING_PROVIDER=local
ADMIN_PASSWORD=choose-a-password
```

4. Run the BrightNest demo store:

```bash
make demo
```

Open **http://localhost:8000** to see the store with the chat widget, and
**http://localhost:8000/admin** to manage documents and see usage.

To use your own documents, put them in `data/documents/` and run `make serve`.
You can also upload them on the admin page.

Prefer OpenAI? Set only `OPENAI_API_KEY` (and remove the Groq lines). The
defaults switch to `gpt-4o-mini` and `text-embedding-3-small`.

## 🌐 Put it on a website

Once the server is online, add this line before `</body>` on any page:

```html
<script src="https://YOUR-SERVER/widget.js" data-color="#26385A" defer></script>
```

| Attribute | What it does |
|---|---|
| `data-color` | Brand colour for the header and send button |
| `data-accent` | Colour of the round launcher button |
| `data-open="true"` | Open the chat as soon as the page loads |
| `data-server` | API address, if it differs from where `widget.js` is served |

The page can also open it from its own buttons: `kbWidget.open()` or
`kbWidget.ask("How long does shipping take?")`.

On WordPress, paste the line into a "Custom HTML" block or a header/footer
plugin. On Shopify, go to **Online Store → Themes → Edit code → theme.liquid**
and paste it before `</body>`.

Set `ALLOWED_ORIGINS=https://client-site.com` so only the client's site can use the bot.

## ☁️ Deploy it online, free

### Render (simplest)
1. Push this repo to your GitHub.
2. At [render.com](https://render.com), choose **New → Blueprint** and pick the repo. `render.yaml` sets everything up.
3. When asked, paste your `LLM_API_KEY` (Groq) and choose an `ADMIN_PASSWORD`.
4. After the first build (about 5 minutes), your live demo is at `https://<name>.onrender.com`.

The free plan sleeps after 15 minutes without visitors, so the first visit
after that takes about a minute.

### Hugging Face Spaces (stays awake longer)
1. Create a Space at [huggingface.co/new-space](https://huggingface.co/new-space) and choose **Docker → Blank**.
2. In the Space's **Settings → Variables and secrets**, add the same values as in `render.yaml` (`LLM_API_KEY` and `ADMIN_PASSWORD` as secrets).
3. Push this repo to the Space. Keep the YAML header at the top of the Space's own `README.md` (`sdk: docker`, `app_port: 7860`).

### Any server
```bash
docker build -t kb-chatbot .
docker run -p 7860:7860 --env-file .env kb-chatbot
```

> **Uploaded documents and the usage log live on the server's disk.** Free
> plans reset that disk when the app restarts or redeploys. For a client's
> production bot, use a plan with a persistent disk, or keep their documents
> in the repo under `DOCUMENTS_DIR`.

## 🖥️ Streamlit version

For a quick internal tool with no website involved:

```bash
make ingest
make run
```

It can also be deployed free on [Streamlit Community Cloud](https://share.streamlit.io):
choose `app.py` and paste your `.env` values into **Secrets**.

## 🔧 Configuration

Every setting lives in `config.py` and can be overridden in `.env` or in your host's environment variables.

| Setting | Default | What it does |
|---|---|---|
| `LLM_API_KEY` / `OPENAI_API_KEY` | — | Key for the chat model (Groq, OpenAI, OpenRouter…) |
| `LLM_BASE_URL` | OpenAI | Any OpenAI-compatible API, e.g. `https://api.groq.com/openai/v1` |
| `CHAT_MODEL` | `gpt-4o-mini` | Model that writes the answers |
| `EMBEDDING_PROVIDER` | `openai` if a key is set, else `local` | `local` is free (MiniLM on CPU); `openai` gives the best quality |
| `DOCUMENTS_DIR` / `DB_DIR` | `data/documents` / `db` | Where documents and the index live |
| `BUSINESS_NAME` | `our company` | Who the bot speaks for |
| `BOT_TITLE` / `BOT_SUBTITLE` / `GREETING` | generic | Text in the widget |
| `EXAMPLE_QUESTIONS` | handbook questions | One-click questions, separated by `\|` |
| `CITE_INLINE` | `true` | `[file.pdf]` citations in the answer text (turn off for customer-facing bots) |
| `ADMIN_PASSWORD` | unset | Turns on `/admin` |
| `MAX_QUESTIONS_PER_IP` | `30` | Questions per visitor per day |
| `DAILY_QUESTION_CAP` | `1000` | Questions per day for the whole bot |
| `ALLOWED_ORIGINS` | `*` | Sites allowed to embed the widget |
| `CONTACT_URL` | this repo | Target of the demo page's "Get one" button |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `200` | Chunk size and overlap, in characters |
| `TOP_K` | `4` | Chunks retrieved per question |
| `MIN_SIMILARITY` | `0.15` OpenAI / `0.25` local | Below this, a chunk counts as irrelevant |
| `DEMO_MODE` / `DEMO_MAX_QUESTIONS` | `false` / `15` | Streamlit app only: public-demo mode |

## 💰 Running costs

- **Free setup** (local embeddings plus Groq): $0, within Groq's free limits.
- **OpenAI setup:** embedding 100 pages costs about $0.01 once, and each answer with `gpt-4o-mini` costs a fraction of a cent.

Always set a monthly spending limit in your LLM provider's dashboard before
sharing a public link.

## 🧪 Development

```bash
make test     # 40+ tests, no API key or network needed
make lint     # ruff
make help     # every available command
```

CI runs on Python 3.10, 3.12 and 3.13. The tests use stand-in engines, which
proves that nothing in the suite makes a billable call.

## 📁 Project structure

```
rag-knowledge-chatbot/
├── server.py             # FastAPI: chat API, widget, demo page, admin, stats
├── app.py                # Streamlit chat interface
├── rag_engine.py         # Retrieval + answer generation (shared by both UIs)
├── ingest.py             # Load → section → chunk → embed → store
├── providers.py          # Embedding + chat model clients (OpenAI, Groq, local)
├── analytics.py          # Question log for the usage report
├── config.py             # All settings in one place
├── static/               # widget.js, demo store page, admin page
├── data/demo/            # Fictional BrightNest store guide (live demo)
├── data/documents/       # Your documents
├── tests/
├── Dockerfile            # Production image
└── render.yaml           # One-click Render deploy
```

## 🩺 Troubleshooting

| Symptom | Fix |
|---|---|
| `No API key is set for the chat model` | Set `LLM_API_KEY` (or `OPENAI_API_KEY`) in `.env` |
| Widget shows a red dot | The server couldn't load: open `/api/health` to see why |
| Bot says it can't find anything | Check the admin page: is the document listed, with sections indexed? |
| A scanned PDF indexes 0 sections | It has no text layer; run OCR on it first |
| First start is slow | The free embedding model (80 MB) downloads once; the Docker image includes it |

## 🔒 Privacy

Questions and the matching document passages are sent to your chosen LLM
provider to write the answer. With `EMBEDDING_PROVIDER=local`, embeddings are
computed on your own server. `data/documents/`, `.env`, the index and the
usage log are git-ignored, so client data never reaches GitHub.

## 📄 License

MIT — see [LICENSE](LICENSE).

## 👤 Author

**Qasim Mushtaq**: AI engineer, MS Robotics & AI at NUST. I build AI
assistants and automation for businesses.
[LinkedIn](https://linkedin.com/in/qasimushtaq) · [GitHub](https://github.com/cassimhossain)
