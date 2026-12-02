# Portal Chatbot Gateway

SSO bridge used by the Client Portal Chatbot page:

- Validates portal Supabase JWT  
- Maps/provisions a CA-Agent API key  
- Proxies CA-Agent UI + API on host port **8910** (API also published on **8911**)

## Setup

```bash
cd gateway
cp .env.example .env
# Set SUPABASE_URL + SUPABASE_ANON_KEY (same as client-portal)
```

## Run (with full CA-Agent stack)

From the **INVOICE_RAG** repo root:

```bash
docker compose up -d --build
```

This starts API, frontend, workers, infra, **and** `gateway` on `:8910` (API on `:8911`).

Health: `curl http://localhost:8910/health`  
API health: `curl http://127.0.0.1:8911/health`

Portal env: `VITE_CA_AGENT_GATEWAY_URL=http://localhost:8910`

## Dev without Docker for gateway only

```bash
# CA-Agent API must already be up on :8911 (and UI reachable for proxy)
./start-gateway.ps1
```

## Production

See `client-portal/DEPLOY_CA_AGENT.md` (VPS + Vercel).
