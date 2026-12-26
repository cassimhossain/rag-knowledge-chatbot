# Shortcuts for the common commands. Run `make help` to see them.
# On a fresh Mac these all work with the built-in python3 — no Homebrew needed.

PYTHON := python3
VENV   := .venv
BIN    := $(VENV)/bin

.DEFAULT_GOAL := help

.PHONY: help setup install ingest reset run serve demo test lint fmt clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

setup: $(VENV)  ## Create the virtualenv and install everything
	@echo "Done. Next: cp .env.example .env, paste your key, then 'make ingest'"

$(VENV):
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -r requirements-dev.txt

install: $(VENV)  ## Install/refresh dependencies
	$(BIN)/pip install -r requirements-dev.txt

ingest: $(VENV)  ## Build the vector database from data/documents/
	$(BIN)/python ingest.py

reset: $(VENV)  ## Wipe the vector database and re-ingest from scratch
	$(BIN)/python ingest.py --reset

run: $(VENV)  ## Launch the Streamlit chat app
	$(BIN)/streamlit run app.py

serve: $(VENV)  ## Launch the web server: widget, demo page and /admin
	$(BIN)/uvicorn server:app --reload --port 8000

demo: $(VENV)  ## Run the BrightNest demo store locally (free local embeddings)
	DOCUMENTS_DIR=data/demo DB_DIR=db-demo EMBEDDING_PROVIDER=local CITE_INLINE=false \
	BUSINESS_NAME="BrightNest Home" BOT_TITLE="BrightNest Help" \
	BOT_SUBTITLE="Answers about orders, shipping and returns" \
	EXAMPLE_QUESTIONS="How long does shipping take?|Can I return bedding?|Do you ship to Canada?" \
	$(BIN)/uvicorn server:app --reload --port 8000

test: $(VENV)  ## Run the test suite
	$(BIN)/pytest

lint: $(VENV)  ## Check formatting and lint rules
	$(BIN)/ruff check .

fmt: $(VENV)  ## Auto-fix lint issues and format
	$(BIN)/ruff check --fix .
	$(BIN)/ruff format .

clean:  ## Remove the virtualenv, caches, and the vector database
	rm -rf $(VENV) db __pycache__ .pytest_cache .ruff_cache
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
