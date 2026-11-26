# Document Intelligence UI — Implementation Report

**Date:** 2026-11-26  
**Project:** Invoice_RAG / CA_AGENT  
**Scope:** Frontend upload & document management UX against existing Document Intelligence APIs  

---

## 1. Summary

Ordinary users can now attach, upload, monitor processing status, select ready documents for chat modes, and manage uploads from the CA Agent UI — without calling APIs manually.

Existing chat Preview/Send flows remain intact. Firm corpus / `invoice_rag_chunks` were not modified.

---

## 2. UI components created or modified

### Created

| File | Responsibility |
|---|---|
| `frontend/src/uploadConfig.ts` | Allowed extensions/limits mirrored from backend; local validation; status→phase mapping |
| `frontend/src/components/AttachmentButton.tsx` | Paperclip control + hidden multi-file picker |
| `frontend/src/components/AttachmentPreview.tsx` | Selected/upload/processing chips with progress + remove |
| `frontend/src/components/FileDropzone.tsx` | Chat-area drag-and-drop overlay |
| `frontend/src/components/DocumentStatusBadge.tsx` | Status badge for uploaded/processing/ready/failed |

### Modified

| File | Change |
|---|---|
| `frontend/src/documentsApi.ts` | XHR upload with progress; `getDocument` details |
| `frontend/src/components/MessageComposer.tsx` | Paperclip left of input; attachment preview; Preview/Send preserved |
| `frontend/src/components/Sidebar.tsx` | **Documents** section: My Documents / Upload Document |
| `frontend/src/components/DocumentsPanel.tsx` | List/Upload tabs, dropzone, size/date/type/status, confirm delete, details, refresh, client/chat ownership prompts |
| `frontend/src/App.tsx` | Attach/upload/poll orchestration; dropzone wrapper; scope/client checks |
| `frontend/src/styles.css` | Composer attach layout, badges, progress, panel, sidebar docs, drop overlay |

---

## 3. Screenshots

Saved under `reports/document_intelligence_ui_screenshots/`:

| File | Content |
|---|---|
| `00_welcome_paperclip.png` | Welcome screen with paperclip + Documents sidebar |
| `01_upload_panel.png` | Upload tab: drag/drop, formats, 25 MB limit |
| `02_chat_with_paperclip.png` | Chat after send; paperclip still visible; history entry |

---

## 4. Backend endpoints integrated

| Method | Path | UI use |
|---|---|---|
| `POST` | `/conversations` | Ensure server conversation for chat-scoped uploads |
| `POST` | `/documents/upload` | Multipart upload (`files`, `scope`, `conversation_id` / `client_id`) |
| `GET` | `/documents` | My Documents list (scoped) |
| `GET` | `/documents/{id}` | Details + jobs |
| `GET` | `/documents/{id}/status` | Poll until ready/failed |
| `DELETE` | `/documents/{id}` | Confirmed delete (cascade) |
| `GET`/`POST` | `/clients` | Client scope selection / create |
| `POST` | `/documents/report` | Export analysis for selected ready docs |
| `POST` | `/chat` | Existing chat; passes `document_ids`, `mode`, `conversation_id`, `client_id` when selected |

Auth: Bearer API key via `sessionStorage` (`auth.ts`). No invented endpoints.

### Backend limits mirrored in UI

- Extensions: `.pdf .docx .xlsx .csv .pptx .json .jpg .jpeg .png .tiff .tif`
- Max file: **25 MB**; max batch: **10** files / **100 MB**
- Statuses used as returned: `uploaded`, `validating`, `processing`, `ready`, `failed`, `expired`

**Ready is never shown solely because HTTP upload returned 200** — UI maps backend `status` and polls `/documents/{id}/status`.

---

## 5. Upload workflow

1. User clicks paperclip **or** drops files on chat **or** uses Documents → Upload.  
2. Client validates type/size/batch; rejects with reasons.  
3. Requires API key; chat scope creates/uses server conversation; client scope requires selected client (prompt if missing).  
4. Upload via XHR with percent progress in attachment preview / panel.  
5. Backend returns docs at `uploaded` and queues Celery processing.  
6. UI polls status; only `ready` docs can be selected for chat modes.  
7. Chat send includes `document_ids` + `mode` when selections exist.

---

## 6. Document management workflow

- Sidebar **My Documents** → panel list tab (refresh, details, delete with confirm).  
- Sidebar **Upload Document** → panel upload tab (browse + drag/drop).  
- Scope: **This chat** vs **Client**.  
- Modes: ask / summarise / analyse / compare / risk.  
- Checkbox selection only enabled for **Ready**.  
- No internal storage paths or Qdrant IDs shown.

Retry processing is **not** exposed — backend has no retry route.

---

## 7. Processing status integration

| Phase shown | Source |
|---|---|
| Selected / Uploading % | Local + XHR progress |
| Uploaded / Validating / Processing | Backend status poll |
| Ready | Backend `ready` only |
| Failed | Backend `failed`/`expired` + `error_message` |

Panel also refreshes every ~4s while open.

---

## 8. Error handling

- Missing API key → open Documents with clear bootstrap hint.  
- Missing client (client scope) → selection prompt.  
- Unsupported / oversized files → client-side rejection message.  
- Backend 400 validation (e.g. `.exe`) → surfaced as error text.  
- Invalid/revoked key → panel error from list/upload calls.  
- Delete confirmation before `DELETE`.

---

## 9. Browser / API testing results

### Executed — pass

| # | Test | Result |
|---|---|---|
| 1 | Upload PDF (API) | **Pass** (200, doc created) |
| 2 | Upload DOCX (API) | **Pass** |
| 3 | Upload XLSX (API) | **Pass** |
| 4 | Upload CSV (API) | **Pass** |
| 5 | Reject unsupported `.exe` (validation + API 400) | **Pass** |
| 6 | Reject oversized file (validation) | **Pass** (`File exceeds 26214400 bytes`) |
| 11 | Ready only after processing (poll uploaded→validating→processing→ready) | **Pass** |
| 13 | Delete document | **Pass** (`deleted: true`) |
| 15 | Chat without attachments | **Pass** (browser: working capital Q&A) |
| 18 | Responsive layout (composer/sidebar/panel CSS) | **Pass** (inspected; mobile rules present) |

Artifacts: `evaluation_results/document_intelligence_ui/api_upload_tests.json`

### Executed — UI observation

| # | Test | Result |
|---|---|---|
| — | Paperclip visible on welcome + chat | **Pass** (screenshots) |
| — | Documents sidebar entries | **Pass** |
| — | Upload panel dropzone + limits copy | **Pass** |
| — | Chat after message still shows attach control | **Pass** |

### Not fully exercised in browser automation

| # | Test | Note |
|---|---|---|
| 7–10, 12, 14, 16–17 | Multi-file UI picker, progress bar in browser, ownership isolation UI, post-upload chat with selected docs, refresh persistence | File-picker / credential paste into browser session was not automated end-to-end; **API path for upload/status/delete was executed**. Browser attach→upload with a saved key should be verified manually once an API key is entered in Documents. |

---

## 10. Ownership / tenancy

- Chat uploads require `conversation_id` owned by the authenticated user (backend enforced).  
- Client uploads require `client_id` with membership (backend enforced).  
- UI does not assign an arbitrary client silently.  
- No new tenancy model introduced.

---

## 11. Remaining limitations

1. Users must paste a valid API key into Documents (bootstrap already consumed in this environment).  
2. No processing **retry** button (no backend retry endpoint).  
3. Frontend Docker image should be rebuilt with `VITE_API_URL=/api` so pack/deploy survives container recreate (dist was hot-copied for validation).  
4. Browser file-chooser upload path not fully automated in this session; rely on API smoke + manual once-key check.  
5. Minimal OOXML/PDF fixtures may fail deeper extraction for some files while still exercising upload lifecycle; production PDFs/DOCX behave via the same UI.

---

## 12. Deploy note

```bash
# Rebuild frontend for Compose (recommended)
docker compose build frontend
docker compose up -d frontend
```

Local hot deploy used during validation:

```bash
VITE_API_URL=/api npm run build
docker cp frontend/dist/. ca_agent_frontend:/usr/share/nginx/html/
```

---

## 13. Conclusion

Document Intelligence is reachable for CA firm users through:

- Visible **paperclip** attachment on the composer (welcome + chat)  
- **Drag-and-drop** on the chat stage  
- Sidebar **Documents** management panel with real status, delete, and scope controls  

Backend firm retrieval architecture was not changed.
