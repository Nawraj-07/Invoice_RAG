# D7 — Document Intelligence Production Hardening Report

**Date:** 2026-11-26  
**Project:** Invoice_RAG / CA_AGENT  
**Basis:** `reports/DOCUMENT_INTELLIGENCE_ACCEPTANCE_REPORT.md` (CONDITIONAL PASS)

---

## 1. Executive summary

D7 closes the four hardening gaps from acceptance: single-use bootstrap, reproducible upload volume ownership, Alembic packaging in the image, password-protected PDF rejection, plus regression/integrity checks.

**Final verdict: CONDITIONAL PASS**

Core security and integrity requirements are verified. Browser UI authentication/panel flows were exercised live; **native file-picker upload and full browser purge/delete click-path remain NOT TESTED** due to automation limits on `<input type="file">` (API lifecycle for those paths was already proven in acceptance).

---

## 2. Initial issues discovered

| ID | Issue |
|----|--------|
| D7.1 | Bootstrap token allowed unlimited user creation |
| D7.2 | `/uploads` volume required manual `chown 1000:1000` |
| D7.3 | `alembic.ini` / migrations not in production image |
| D7.4A | Password-protected PDFs not explicitly rejected |
| D7.4B | Browser UI E2E not previously run |
| Ops | Entrypoint CRLF on Windows broke first rebuild (`exec /entrypoint.sh: no such file`) — fixed to LF |

---

## 3. Files modified / added

| Path | Change |
|------|--------|
| `backend/app/models/bootstrap_state.py` | **Added** singleton bootstrap state model |
| `backend/app/document_intelligence/bootstrap.py` | **Added** atomic single-use bootstrap + recovery create-user |
| `backend/app/document_intelligence/auth.py` | Bootstrap header validate-only (no consume) |
| `backend/app/document_intelligence/routes.py` | Single-use `/auth/bootstrap`, status, `/auth/users` recovery |
| `backend/migrations/alembic/versions/d70_004_bootstrap_state.py` | **Added** migration; auto-consume if users exist |
| `backend/app/models/__init__.py`, `backend/app/db.py` | Register `BootstrapState` |
| `backend/docker/entrypoint.sh` | **Added** ownership fix + privilege drop |
| `backend/Dockerfile` | Entrypoint, Alembic COPY, `/uploads` prep |
| `backend/app/document_intelligence/validation.py` | Encrypted PDF detection/reject |
| `backend/app/document_intelligence/extract.py` | Encrypted PDF refuse at extract |
| `docs/UPLOAD_VOLUME_PERMISSIONS.md` | **Added** ownership model docs |
| `backend/tests/test_document_intelligence_bootstrap.py` | **Added** |
| `backend/tests/test_document_intelligence_encrypted_pdf.py` | **Added** |
| `docker-compose.yml` | Unchanged mounts (entrypoint handles ownership) |

---

## 4. D7.1 Bootstrap security — **PASS**

### Design
- Table `bootstrap_state` (singleton `id=1`).
- Valid token + `SELECT … FOR UPDATE` then create user and set `consumed_at`.
- Invalid token fails **before** consume.
- Migration `d70_004` marks consumed if users already exist (`consumed_existing_users`).
- Recovery without reopening bootstrap: authenticated `POST /auth/users`.

### Verification

| Case | Result |
|------|--------|
| Invalid token | **PASS** — HTTP 403 `Invalid bootstrap token.` |
| Second bootstrap (already consumed) | **PASS** — HTTP 403 `Bootstrap already consumed…` |
| Status endpoint | **PASS** — `{"bootstrap_consumed":true,"bootstrap_available":false}` |
| Container restart reactivates bootstrap | **PASS** — still consumed in DB |
| Unit tests | **PASS** — `test_document_intelligence_bootstrap.py` |
| Secrets in app logs | **PASS** — token not logged; only `user_id` on success |

---

## 5. D7.2 Volume ownership — **PASS**

### Design
Entrypoint as root: create `/uploads`, chown only if marker missing or uid 1000 cannot write, then `setpriv` to uid/gid 1000.

### Verification

| Check | Result |
|-------|--------|
| Main process uid | **PASS** — `/proc/1/status` Uid **1000** |
| Marker present | **PASS** — `/uploads/.ca_agent_uid1000` |
| Writable as appuser | **PASS** — `docker compose exec -u 1000 … test -w /uploads` |
| Existing upload dirs retained | **PASS** — prior `3/`, `5/` dirs still present |
| Docs | **PASS** — `docs/UPLOAD_VOLUME_PERMISSIONS.md` |

---

## 6. D7.3 Alembic packaging — **PASS**

| Check | Result |
|-------|--------|
| `/app/alembic.ini` in image | **PASS** |
| Migration versions in image | **PASS** (includes `d70_004`) |
| `alembic current` in container | **PASS** — `d70_004 (head)` |
| `alembic history` in container | **PASS** |
| Driver URL | **PASS** — `postgresql+psycopg://` preserved |
| Auto-migrate on startup | **PASS** — not run automatically |
| Unexpected schema churn | **PASS** — only intentional `d70_004` |

---

## 7. D7.4A Password-protected PDF — **PASS**

| Check | Result |
|-------|--------|
| Unit: encrypted detected | **PASS** |
| Unit: validator rejects | **PASS** — `Password-protected PDFs are not supported.` |
| Live validator in container | **PASS** — `ENC_VALIDATOR False …` |
| Does not become `ready` via validator | **PASS** — rejected before store when validated at upload |
| No encryption bypass | **PASS** |

---

## 8. D7.4B Browser UI E2E — **PARTIAL / NOT FULLY TESTED**

Executed against `http://127.0.0.1:8080/` (frontend rebuilt):

| Step | Status |
|------|--------|
| Open UI / Documents panel | **PASS** |
| Authenticate via API key field + Save | **PASS** |
| Chat / Client scope controls | **PASS** |
| Client dropdown populated | **PASS** (existing clients listed) |
| Mode buttons (ask/summarise/analyse/compare/risk) | **PASS** (visible) |
| Native file-picker upload | **NOT TESTED** (browser automation cannot drive OS file dialog / file input reliably) |
| Upload progress → ready in UI | **NOT TESTED** (depends on file picker) |
| UI delete / purge click-path | **NOT TESTED** |
| Unsupported/oversized via UI | **NOT TESTED** |
| Refresh during processing | **NOT TESTED** |

Temporary E2E API key was **revoked** after UI auth checks; temp key files removed.

API-level upload/delete/purge/isolation remain covered by prior acceptance + unit tests.

---

## 9. Regression test results — **PASS**

```
102 passed
```

Includes DI unit/bootstrap/encrypted-PDF, D2–D4 domain, D5 evaluation, D6 retrieve/citations.

---

## 10. Docker service health — **PASS**

| Service | Status |
|---------|--------|
| api | healthy (uid 1000) |
| worker | healthy |
| beat | up |
| clamav | healthy |
| frontend | healthy |
| postgres / redis / qdrant | healthy |

---

## 11. Database and Qdrant integrity — **PASS**

| Check | Result |
|-------|--------|
| `alembic_version` | `d70_004` |
| Firm documents count | **806** (unchanged role) |
| Firm `document_chunks` count | **141156** |
| `invoice_rag_chunks` points | **141156** (unchanged) |
| `/data` read-only | **PASS** — write probe `OSError` |
| Upload volume private | **PASS** — mode `750`, only api/worker/beat mount |

Corpus file contents under `D:\data` were not rewritten; RO mount + unchanged DB/Qdrant counts used as safe integrity evidence (no destructive corpus scan).

---

## 12. Remaining risks

1. Browser file-picker E2E still incomplete — recommend one manual smoke upload in UI before production cutover.
2. `POST /auth/users` allows any authenticated user to mint new API keys — acceptable recovery path; tighten to admin-role later if multi-tenant staff expands.
3. Bootstrap token remains in `.env` after consumption — rotate/remove from deploy secrets once consumed.
4. Entrypoint must stay LF-encoded on Windows checkouts (document in deploy notes).

---

## 13. Exact verification commands

```powershell
# Migration (already applied)
docker compose run --rm --no-deps -e DATABASE_URL=postgresql+psycopg://rag:rag@postgres:5432/invoice_rag api alembic -c alembic.ini upgrade head

# Rebuild
docker compose up -d --build

# Ownership / Alembic
docker compose exec -T api sh -c "grep '^Uid:' /proc/1/status"
docker compose exec -u 1000 -T api sh -c "test -w /uploads && echo APPUSER_UPLOAD_WRITABLE"
docker compose exec -T -e DATABASE_URL=postgresql+psycopg://rag:rag@postgres:5432/invoice_rag api alembic -c alembic.ini current
docker compose exec -T -e DATABASE_URL=postgresql+psycopg://rag:rag@postgres:5432/invoice_rag api alembic -c alembic.ini history

# Bootstrap
curl.exe -s http://127.0.0.1:8000/auth/bootstrap/status
# second attempt with valid token → 403 consumed
# wrong token → 403 invalid

# Firm integrity
docker compose exec -T api python -c "from qdrant_client import QdrantClient; import os; c=QdrantClient(url=os.environ['QDRANT_URL']); print(c.get_collection('invoice_rag_chunks').points_count)"

# Tests
cd backend
python -m pytest tests/test_document_intelligence_bootstrap.py tests/test_document_intelligence_encrypted_pdf.py tests/test_document_intelligence_validation.py tests/test_document_intelligence_access.py tests/test_document_intelligence_qdrant.py tests/test_document_intelligence_storage.py tests/test_document_intelligence_auth.py tests/test_domain_packs.py tests/test_domain_resolver.py tests/test_domain_pipeline_d4.py tests/test_evaluation_d5.py tests/test_retrieve_d6.py tests/test_retrieve_d62.py tests/test_citations_d6.py tests/test_citations.py -q
```

---

## Final verdict

**CONDITIONAL PASS** — D7.1, D7.2, D7.3, D7.4A, regression, and firm-corpus integrity **PASS**. D7.4B browser coverage is **partial** (auth/panel/client scope verified; file-picker upload/delete/purge UI paths **NOT TESTED**).
