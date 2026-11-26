# CA Agent

Hybrid CA / accounting assistant for Indian practice. It answers from indexed firm PDFs (RAG), general tax/accounting knowledge, deterministic calculations, optional web search, and drafting — with a ChatGPT-style UI.

## What it does

- **Firm documents (RAG)** — retrieves grounded answers from embedded PDFs in Qdrant, with citations
- **Professional / general knowledge** — GST, ITC, tax audit, company law themes with CA-style prompts and legal-registry checks
- **Calculations** — GST, TDS, EMI, interest, ratios, and similar math without LLM guessing
- **Hybrid routing** — conversational, firm, professional, web, hybrid, writing, and calc routes
- **Background ingest** — Celery worker + Redis for parse → chunk → embed jobs

## Stack

| Layer | Tech |
|---|---|
| Frontend | React + Vite, served by Nginx in Docker (`:8080`) |
| API | FastAPI (`:8000`) |
| Worker | Celery (same backend image) |
| Data | PostgreSQL 16, Qdrant, Redis |
| Models | OpenAI embeddings + chat (key via `.env`) |

Compose project name: `ca_agent`. Postgres DB / Qdrant collection keep historical `invoice_rag*` names so existing data stays intact. Volumes are pinned to `rag_bot_*` — **do not** run `docker compose down -v` or volume prune.

---

## Start with Docker

```powershell
cd D:\workspace\INVOICE_RAG
docker compose up -d --build
```

Open the UI: **http://127.0.0.1:8080**  
API (optional): **http://127.0.0.1:8000**

### Useful commands

```powershell
# Status
docker compose ps

# API logs
docker compose logs -f api

# Stop (keeps volumes / data)
docker compose down

# Restart without rebuild
docker compose up -d
```

Requires Docker Desktop running and a project `.env` with `OPENAI_API_KEY` (and optional Tavily for web search).
