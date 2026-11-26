# Phase 1 — Manual Testing Handoff

**Status:** Automated baseline **PASS** (after one firm-RAG timeout fix).  
**D9:** Not started yet — waiting for your manual chat check.

---

## URLs

| Service | URL |
|---|---|
| **Frontend (use this)** | http://127.0.0.1:8080/ |
| **Backend API** | http://127.0.0.1:8000/ |
| **Health** | http://127.0.0.1:8000/health |

Docker services currently up: `api`, `frontend`, `worker`, `beat`, `postgres`, `redis`, `qdrant`, `clamav`.

Alembic head: `d70_004`.  
Firm collection: `invoice_rag_chunks` = **141,156** points.

---

## Do you need an API key in the UI?

| Use case | Need `cak_…` key in UI? |
|---|---|
| Normal firm / general chat (Preview + Send) | **No** (`AUTH_REQUIRED=false`) |
| PDF / document upload via paperclip | **Yes** |

Bootstrap registration is already consumed. A manual-test Document Intelligence key was created inside the API container.

**Get your upload key (run locally in PowerShell/terminal):**

```powershell
docker exec ca_agent_api cat /tmp/manual_test_api_key.txt
```

Paste that value into the composer **Save key** field (above the paperclip).  
Do not commit or share that key.

OpenAI chat key is already configured on the server (`.env`); you do **not** paste the OpenAI key into the UI.

---

## Exact steps — normal RAG (no attachment)

1. Open http://127.0.0.1:8080/
2. Click **New chat** (optional).
3. Ask e.g. `Explain working capital in one short sentence.`
4. Click **Send** (or Enter).
5. Confirm an answer appears; optional **Show details** / **Preview**.
6. Ask a follow-up: `Give one numeric example.`

---

## Exact steps — PDF upload Q&A (D8)

1. Save the `cak_…` key as above.
2. Click the **paperclip** (or drag a PDF onto the chat).
3. Select a PDF (≤ 25 MB).
4. Wait until the chip shows **Ready** (not just Uploading).
5. Ask e.g. `What is the invoice number and total amount?`
6. Confirm the answer cites the uploaded file/page and matches the PDF.
7. Follow-up e.g. `What GSTIN is on the document?`
8. Optional: click **×** on the chip (removes from chat only). Use **Delete from server…** only if you intend permanent delete.

**While status is Processing:** Send should be blocked with a clear message.

**Invalid file:** try an `.exe` — should be rejected.

---

## Automated checks already run

All passed in `evaluation_results/phase1_chatbot_readiness/results.json`:

- API health  
- Firm chat + follow-up + Preview dry-run  
- EXE rejection  
- PDF upload → Ready → grounded Q&A + follow-up  
- Qdrant firm points unchanged (141156); uploads in `ca_agent_uploads`

**Fix applied before handoff:** Qdrant entity-scroll timeouts no longer 500 `/chat` (`retrieve.py` fail-soft + regression test). Hot-copied into the running API container; rebuild backend image later so it survives recreate.

---

## What remains for you

1. Open the frontend URL and run the two manual flows above.  
2. Tell me if anything fails (screenshot / error text).  
3. When you’re satisfied, reply to continue **Phase 2 — D9 Structured Document Intelligence**.

I will **not** start D9 until you confirm Phase 1 manual testing is OK (or explicitly tell me to proceed).
