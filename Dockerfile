# Production image for server.py: website widget, demo page, admin page.
# Works on Hugging Face Spaces (Docker), Render, Railway, Fly.io or any VPS.
FROM python:3.12-slim

# Hugging Face Spaces runs containers as user 1000; this works everywhere else too.
RUN useradd --create-home --uid 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PORT=7860
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Download the free local embedding model at build time, so the first visitor
# does not wait for an 80 MB download.
RUN python -c "from chromadb.utils.embedding_functions import DefaultEmbeddingFunction as E; E()(['warm up'])"

COPY --chown=user . .

EXPOSE 7860
CMD uvicorn server:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips="*"
