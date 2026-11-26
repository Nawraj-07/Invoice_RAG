# CA_AGENT — Document Intelligence Acceptance Report

**Date:** 2026-11-26  
**Scope:** Deployment readiness, ops execution, end-to-end acceptance, D2–D6 regression  
**Decisions under test:** Tenancy 1A · Qdrant 2A (`ca_agent_uploads`)

---

## Executive verdict

**CONDITIONAL PASS — ready for controlled internal use after addressing production risks below.**

Core upload → process → five modes → isolation → delete/retention → firm-corpus safety were **executed and passed**. A few production hardening gaps remain (bootstrap multi-user, upload volume permissions, migration packaging).

---

## 1. Deployment status

| Item | Status | Evidence |
|------|--------|----------|
| `docker compose up -d --build` | **PASS** | All required services started |
| API healthy | **PASS** | `ca_agent_api` healthy on `:8000` |
| Frontend healthy | **PASS** | `ca_agent_frontend` healthy on `:8080` |
| Worker healthy | **PASS** | Registers `process_uploaded_document`, `purge_expired_uploads` |
| Beat running | **PASS** | After schedule path fix → `/tmp/celerybeat-schedule` |
| ClamAV healthy | **PASS** | `ca_agent_clamav` healthy; EICAR detected |
| Postgres / Redis / Qdrant | **PASS** | Healthy; external volumes **not** reset |
| `D:\data` read-only | **PASS** | Write probe → `OSError: [Errno 30] Read-only file system` |
| Uploads volume | **PASS** (ops fix applied) | Named volume `ca_agent_uploads_storage`; required `chown 1000:1000` once |

### Deploy fixes applied during audit (ops only)

1. Appended `BOOTSTRAP_ADMIN_TOKEN` to `.env` (value not logged).
2. Beat command: `--schedule /tmp/celerybeat-schedule` (appuser cannot write `/app`).
3. Alembic `env.py`: keep `postgresql+psycopg://` (psycopg3).
4. `app/models/__init__.py` + worker import so Celery resolves tenancy FKs.
5. One-time `chown -R 1000:1000 /uploads` for volume permissions.

---

## 2. Database migration status

| Check | Status | Detail |
|-------|--------|--------|
| Prior state | `alembic_version` missing; `search_tsv` already present | d63 applied historically via SQL |
| Chain | **PASS** | `d63_001` → `d70_001` → `d70_002` → `d70_003` |
| `alembic upgrade head` | **PASS** | Ran via compose with backend mount |
| Current revision | **PASS** | `d70_003` |
| Tables created | **PASS** | `users`, `api_keys`, `clients`, `client_members`, `conversations`, `conversation_messages`, `uploaded_documents`, `uploaded_document_pages`, `uploaded_document_chunks`, `document_processing_jobs`, `conversation_documents` |
| DB reset | **Not performed** | Firm `documents` / `document_chunks` intact (806 docs / 141156 chunks) |

---

## 3. Authentication / bootstrap status

| Check | Status | Detail |
|-------|--------|--------|
| Bootstrap without token | **PASS** | HTTP 403 |
| Bootstrap with token | **PASS** | Creates user + one-time API key |
| Invalid Bearer key | **PASS** | HTTP 401 on `/me` |
| Valid Bearer key | **PASS** | HTTP 200 on `/me` |
| Keys hashed in DB | **PASS** | SHA-256 hex (64 chars); no `cak_` plaintext in `key_hash` |
| Unlimited bootstrap users | **FAIL (design gap)** | Same bootstrap token can create many users; no single-admin lock / rate limit |

Secrets were not printed in this report.

---

## 4. Docker service health (final)

| Service | Status |
|---------|--------|
| api | healthy |
| worker | healthy |
| beat | up (schedule in `/tmp`) |
| clamav | healthy |
| frontend | healthy |
| postgres | healthy |
| redis | healthy |
| qdrant | healthy |

---

## 5. Upload and extraction results

| Test | Status | Detail |
|------|--------|--------|
| PDF upload → ready | **PASS** | Status transition to `ready`; pages/chunks created |
| DOCX upload → ready | **PASS** | |
| XLSX upload → ready | **PASS** | Client-scoped |
| CSV upload → ready | **PASS** | |
| Page/chunk records | **PASS** | DB showed 1 page / 1 chunk per sample doc |
| Vectors in `ca_agent_uploads` only | **PASS** | Collection created; firm collection untouched |
| Initial worker FK failure | **PASS after fix** | Model metadata import fixed; requeue succeeded |

Sample final DB rows (non-deleted): PDF/DOCX/XLSX/CSV `ready` with pages/chunks populated.

---

## 6. Five-mode functionality results

| Mode | Status | Notes |
|------|--------|-------|
| Ask | **PASS** | Grounded; sources present |
| Summarise | **PASS** | Grounded; sources present |
| Analyse | **PASS** | `calculation_details.sum` returned; Decimal parse OK (`25031.00` on sample) |
| Compare | **PASS** | Two docs; sources=2 |
| Risk | **PASS** | Grounded answer returned |

Firm dry-run without upload scope: **PASS** (`route=professional`, not `uploaded_documents`).

---

## 7. Ownership / isolation results

| Test | Status | Detail |
|------|--------|--------|
| Other user GET document | **PASS** | HTTP 403 |
| Other user chat with stolen doc id | **PASS** | HTTP 403 |
| Chat-scope list isolation | **PASS** | Doc not listed under other conversation |
| Firm path does not use upload collection | **PASS** | Unscoped `/chat` dry-run ≠ `uploaded_documents` |

---

## 8. Deletion and retention results

| Test | Status | Detail |
|------|--------|--------|
| DELETE document | **PASS** | HTTP 200; subsequent GET 404 |
| Cascade purge task | **PASS** | Forced `expires_at` past; `purge_expired_uploads` deleted doc 9 |
| Remaining expired rows | **PASS** | `remaining_expired = 0` after purge |
| Access-time expiry (410) | **PASS** | `require_document_access` → 410 when `expires_at` past |
| Beat schedule registered | **PASS** | Hourly `purge-expired-uploads-hourly` |

---

## 9. Security validation results

| Test | Status | Detail |
|------|--------|--------|
| Reject `.exe` | **PASS** | HTTP 400 |
| Reject `.xlsm` | **PASS** | HTTP 400 |
| Reject `.zip` | **PASS** | HTTP 400 |
| PDF magic mismatch | **PASS** | HTTP 400 |
| Oversized file (>25 MB) | **PASS** | Validator rejects |
| ClamAV EICAR | **PASS** | `Malware detected: Eicar-Test-Signature` |
| Password-protected PDF | **NOT TESTED** | No sample exercised |
| Corrupt OOXML deep cases | **NOT TESTED** | Beyond zip/magic rejects |
| Public file URL exposure | **PASS** (design) | No public download route observed; private volume only |

---

## 10. D2–D6 regression results

| Suite | Status | Result |
|-------|--------|--------|
| DI unit tests | **PASS** | Included in combined run |
| D2–D4 domain | **PASS** | `test_domain_packs`, `test_domain_resolver`, `test_domain_pipeline_d4` |
| D5 evaluation | **PASS** | `test_evaluation_d5` |
| D6 retrieve/citations | **PASS** | `test_retrieve_d6`, `test_retrieve_d62`, `test_citations_d6`, `test_citations` |
| Combined count | **PASS** | **76** DI+D2–D5 passed; **19** D6 citation/retrieve passed |

Live firm ingest/re-embed: **not run** (by design / protection rules).

---

## 11. `invoice_rag_chunks` before/after

| Moment | Points |
|--------|--------|
| Before DI acceptance uploads | **141156** |
| After uploads / modes / deletes / purge | **141156** |

**Unchanged.** Upload vectors lived only in `ca_agent_uploads` (observed counts 4→7→6 as docs processed/deleted).

PostgreSQL firm corpus: **806** documents / **141156** chunks unchanged in role (still present).

---

## 12. Failed, skipped, or blocked tests

| Item | Status | Notes |
|------|--------|-------|
| Bootstrap single-admin enforcement | **FAIL** | Token allows unlimited user creation |
| Password-protected PDF | **NOT TESTED** | |
| Frontend UI click-path E2E | **NOT TESTED** | API/contracts verified; browser automation not run |
| Concurrent Qdrant index 409 | Observed then recovered | Parallel first-time index creation; later requeue **PASS** |
| Image Dockerfile migrations copy | Gap | Alembic run required bind-mount of `backend/` |

---

## 13. Remaining production risks

1. **Upload volume permissions** — named volume defaults to root; must `chown 1000:1000 /uploads` (or entrypoint) after first create.
2. **Bootstrap endpoint** — powerful shared secret; needs disable-after-first-use or admin-only policy for production.
3. **ClamAV cold start** — virus DB update can delay first scans; keep `CLAMAV_FAIL_OPEN=false` in prod.
4. **Beat schedule on `/tmp`** — lost on container recreate (acceptable; tasks re-register); consider persistent beat volume later.
5. **PaddleOCR / Docling** — optional / flagged off; scanned-image OCR completeness not acceptance-proven beyond code path.
6. **Alembic not in image filesystem** — ops must mount `backend` or copy `migrations/` + `alembic.ini` into the image for future upgrades.
7. **AUTH_REQUIRED=false** — firm `/chat` remains open without Bearer; uploads always require auth (as designed for compatibility).

---

## 14. Final readiness verdict

| Area | Verdict |
|------|---------|
| Firm corpus protection | **PASS** |
| Upload isolation (Qdrant 2A) | **PASS** |
| Tenancy + ownership (1A) | **PASS** (with bootstrap hardening gap) |
| Processing pipeline | **PASS** |
| Five AI modes | **PASS** |
| Retention / deletion | **PASS** |
| Security rejects + ClamAV EICAR | **PASS** |
| D2–D6 regression | **PASS** |
| **Overall** | **CONDITIONAL PASS** |

Safe to use in a controlled internal environment after:

1. Persisting upload volume ownership fix in deploy runbooks/entrypoint.  
2. Restricting or disabling bootstrap after initial admin provisioning.  
3. Packaging Alembic assets into the backend image for future migrations.

---

## Protection rules compliance

| Rule | Observed |
|------|----------|
| No modify/delete under `D:\data` | Complied |
| `D:\data` RO in API | Complied |
| No modify/delete `invoice_rag_chunks` | Complied (count unchanged) |
| No firm re-embed/re-ingest | Complied |
| Upload vectors only in `ca_agent_uploads` | Complied |
| No volume prune / DB reset | Complied |
| No destructive compose `-v` | Complied |
