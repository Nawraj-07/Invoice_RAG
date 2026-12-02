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
| Frontend / gateway | React + Vite via portal gateway (`:8910`) |
| API | FastAPI (`:8911` on host; `:8000` inside container) |
| Worker | Celery (same backend image) |
| Data | PostgreSQL 16, Qdrant, Redis |
| Models | OpenAI embeddings + chat (key via `.env`) |

Compose project name: `ca_agent`. Postgres DB / Qdrant collection keep historical `invoice_rag*` names so existing data stays intact. Volumes are pinned to `rag_bot_*` — **do not** run `docker compose down -v` or volume prune.

---

## Start with Docker

**First time only** — create external volumes (required by compose):

```bash
docker volume create rag_bot_postgres_storage
docker volume create rag_bot_qdrant_storage
```

On **Linux/VPS**, also set a real data folder in `.env` (Windows default is `D:/data`):

```bash
mkdir -p /opt/finaxis/data
# in .env:
# HOST_DATA_ROOT=/opt/finaxis/data
```

```powershell
cd D:\workspace\INVOICE_RAG
docker compose up -d --build
```

Open the UI (gateway): **http://127.0.0.1:8910**  
API: **http://127.0.0.1:8911**  
Portal Chatbot env: `VITE_CA_AGENT_GATEWAY_URL=http://localhost:8910`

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
