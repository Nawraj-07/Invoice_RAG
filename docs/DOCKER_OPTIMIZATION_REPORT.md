# Docker Optimization & Production Hardening Report

Date: 2026-11-25  
Project: CA_AGENT (renamed from Invoice_RAG)  
Passes: Full containerization + production hardening

**Rename note:** Compose project/images/containers are `ca_agent*`. Postgres DB name `invoice_rag` and Qdrant collection `invoice_rag_chunks` are **unchanged** so live data stays intact. Docker volumes remain `rag_bot_*`.

## 1. Architecture summary

```text
Browser :8080
  → frontend (Nginx)  serves SPA + proxies /api/* → api:8000
  → api (FastAPI, CA_AGENT-backend, non-root)
  → worker (Celery, same image)
  → postgres:16  (volume: rag_bot_postgres_storage)
  → redis:7
  → qdrant:v1.20.2  (volume: rag_bot_qdrant_storage)
  → D:/data → /data (read-only)
```

Normal operation does **not** require host Node or Python. One command:

```powershell
cd D:\workspace\CA_AGENT
docker compose up -d --build
```

Open: **http://127.0.0.1:8080**

---

## 2. Changes made (and why)

| Change | Reason |
|---|---|
| Shared `CA_AGENT-backend` for api + worker | Avoid duplicate dependency installs |
| Non-root `appuser` in backend image | Least privilege |
| Backend `.dockerignore` | Smaller/safer build context |
| Frontend multi-stage Node → Nginx | No Node in runtime image |
| Nginx `/api/` reverse proxy + `VITE_API_URL=/api` | Same-origin browser calls; no localhost in containers |
| External volumes `rag_bot_*` | Preserve live Postgres/Qdrant data |
| `name: CA_AGENT` in Compose | Stable project naming |
| Pin `qdrant/qdrant:v1.20.2` | Avoid `:latest` drift (was already 1.20.2) |
| Unpublish Postgres/Redis/Qdrant host ports | Reduce accidental host exposure |
| Postgres creds via `${POSTGRES_*}` with same defaults | Secrets not hardcoded; **password not rotated** |
| Celery worker healthcheck (`inspect ping`) | Positive readiness signal |
| `PYTHONUNBUFFERED` / `PYTHONDONTWRITEBYTECODE` | Cleaner logs; no `.pyc` noise |
| Frontend `npm ci` only | Lockfile-reproducible builds |
| Nginx gzip + long-cache `/assets/` | Faster static delivery |
| Nginx `resolver 127.0.0.11` + variable upstream | Survive API container IP changes after restart |

**Not done (by design):** backend multi-stage (PyMuPDF dominates size); deleting orphan `CA_AGENT_*` volumes or old image tags; any RAG/ingest changes.

---

## 3. Image sizes (before → after)

| Image | Pre-containerization | After containerization | After hardening |
|---|---|---|---|
| Backend API | `CA_AGENT-api` **531MB** | `CA_AGENT-backend` **473MB** | **473MB** |
| Backend Worker | `CA_AGENT-worker` **564MB** | same backend **473MB** | **473MB** |
| Frontend | host Vite only | **73.9MB** | **73.9MB** |
| Qdrant | `:latest` 287MB | `:latest` | **`v1.20.2` 287MB** (pinned) |

Hardening did not chase further size cuts; reliability/security changes were prioritized.

### Image size ≠ disk usage

`docker images` reports virtual size. Shared layers are stored once. Old tags (`CA_AGENT-api`, `CA_AGENT-worker`) and unused `CA_AGENT_*` volumes may still appear until **manual** cleanup — never auto-pruned here.

| `docker system df` (approx after hardening) | |
|---|---|
| Images | ~3.96GB |
| Volumes | ~1.35GB (data intact) |
| Build cache | ~5.8GB (expected after rebuilds) |

---

## 4. Security & reliability

- Secrets: live keys stay in host `.env` (not committed); Compose overrides connection URLs to service names.
- Host publish: only **8080** (UI) and **8000** (API debug). Infra is Docker-network-only.
- Healthchecks: postgres, redis, qdrant, api, frontend, worker.
- Restart policy: `unless-stopped` on all services.
- Data: external `rag_bot_*` volumes; `D:\data` RO.
- Nginx re-resolves `api` via Docker DNS after restarts (fixes post-restart 502).

---

## 5. Validation results

| Check | Result |
|---|---|
| Six services up | Pass (all healthy) |
| UI `http://127.0.0.1:8080/` | HTTP 200 |
| Nginx `/api/health` | Pass |
| API `:8000/health` | Pass (`data_root=/data`) |
| Redis `PING` | PONG |
| Postgres `pg_isready` | Pass |
| Celery `inspect ping` | `pong` |
| Qdrant points (internal) | **137,830**, status green |
| Volumes | still `rag_bot_postgres_storage` / `rag_bot_qdrant_storage` |
| `/data` | `RW=false` |
| After `docker compose restart` | Points unchanged; services healthy |
| After `docker compose restart api` | `/api/health` via Nginx still OK (DNS fix) |
| Host Node/Python required for Docker UX | No |

---

## 6. Remaining limitations / risks

1. **Legacy volume names** (`rag_bot_*`) — intentional; renaming would risk data loss.
2. **Orphan volumes** `CA_AGENT_postgres_storage` / `CA_AGENT_qdrant_storage` — Compose warns; leave until verified unused.
3. **Old image tags** `CA_AGENT-api` / `CA_AGENT-worker` — safe to `docker rmi` later; never prune volumes with them.
4. **Host tooling** — localhost:5432/6379/6333 no longer published; use `docker compose exec` or temporarily add ports.
5. **Secrets** — still file-based `.env`, not a vault; fine for local Docker Desktop, not multi-tenant cloud.
6. **Default DB password `rag`** — unchanged for data safety; rotate only with a deliberate migration plan.
7. **npm audit** reports some frontend build-time advisories — not in the Nginx runtime image.

---

## 7. Commands (PowerShell)

All from `D:\workspace\CA_AGENT`:

```powershell
# Start / rebuild
docker compose up -d --build

# Status
docker compose ps

# Logs
docker compose logs -f --tail=100
docker compose logs -f api worker

# Health
Invoke-RestMethod http://127.0.0.1:8080/api/health
Invoke-RestMethod http://127.0.0.1:8000/health

# Celery
docker exec CA_AGENT_worker celery -A app.celery_app.celery_app inspect ping -t 10

# Qdrant points (infra not on host)
docker exec CA_AGENT_api python -c "import urllib.request,json; d=json.load(urllib.request.urlopen('http://qdrant:6333/collections/CA_AGENT_chunks')); print(d['result']['points_count'])"

# Safe restart (keeps volumes)
docker compose restart

# Safe stop
docker compose stop
# or: docker compose down
# NEVER: docker compose down -v
# NEVER: docker volume prune / docker system prune -a
```

### Local Vite (optional, separate from production Docker UX)

```powershell
docker compose up -d api worker postgres redis qdrant
cd frontend
# VITE_API_URL=http://127.0.0.1:8000 in .env.development
npm run dev
```

---

## 8. Mentor takeaway

You already had a working six-service stack. This pass made it **safer to operate**: pinned Qdrant, closed infra ports, env-based DB settings (same password), worker health, and Nginx DNS that survives API restarts — without touching RAG data or `D:\data`.
