# D8 — Chat-Native Document Attachment Report

**Date:** 2026-11-26  
**Project:** Invoice_RAG / CA_AGENT  
**Scope:** Frontend-only simplification — attach → Ready → ask inside chat  

---

## Final verdict: **CONDITIONAL PASS**

Core workflow is implemented and verified end-to-end against the live backend:

**Upload PDF → processing → Ready → `/chat` with `document_ids` + `mode=ask` → answer grounded in the uploaded PDF (`answer_source=uploaded_documents`).**

Firm RAG remains intact (`invoice_rag_chunks` still **141,156** points). Documents dashboard/sidebar/panel removed from the active UI.

**Conditional** because browser native file-picker upload was not fully automated in this session (API + UI chrome verified; picker-driven browser upload remains a manual check once an API key is saved in the composer).

---

## 1. D8.1 findings (confirmed)

| Item | Status before D8 |
|---|---|
| Paperclip / preview / XHR progress / status poll | Already present |
| FileDropzone | Already present |
| `documentsApi` + `/chat` `document_ids`/`mode` | Already present |
| Extra Documents sidebar / topbar / `DocumentsPanel` | Present — **removed from flow in D8** |

Backend contracts reused (no backend edits):

- `POST /documents/upload` (`files`, `scope=chat`, `conversation_id`)
- `GET /documents/{id}/status`
- `DELETE /documents/{id}` (only on explicit confirm)
- `POST /chat` with `document_ids`, `conversation_id`, `mode: "ask"`
- Upload vectors: `ca_agent_uploads`
- Firm vectors: `invoice_rag_chunks`

Upload size limit: backend **25 MB** = frontend **25 MB** (aligned).

---

## 2. Files modified

| File | Change |
|---|---|
| `frontend/src/App.tsx` | Chat-native only; scope=chat uploads; Ready→`document_ids`+`mode=ask`; block send while processing; remove-from-chat vs confirm delete |
| `frontend/src/components/Sidebar.tsx` | Removed Documents section |
| `frontend/src/components/MessageComposer.tsx` | Inline API-key prompt; simplified props |
| `frontend/src/components/AttachmentPreview.tsx` | Remove-from-chat vs “Delete from server…” |
| `frontend/src/components/AttachmentButton.tsx` | Picker accept `.pdf,.docx,.xlsx,.csv` |
| `frontend/src/styles.css` | Inline key prompt / delete-link styles |

**Not deleted (unused in flow):** `DocumentsPanel.tsx` remains in tree but is not rendered.

**Backend:** no changes.

---

## 3. Documents navigation removed

Verified in browser (`http://127.0.0.1:8080/?v=d8`):

- No sidebar **Documents** / My Documents / Upload Document  
- No topbar **Documents** button  
- No `DocumentsPanel` drawer  
- History + New chat + paperclip + Preview + Send retained  

Screenshot: `reports/d8_screenshots/`

---

## 4. Attachment UI (chat-native)

Composer layout:

`[Paperclip] [message…] [Preview] [Send]`

- File preview: type icon, name, size, status badge  
- Upload progress bar while uploading  
- Status from backend poll: uploaded / validating / processing / **ready** / failed  
- Drag-and-drop overlay preserved via `FileDropzone`  
- Missing API key → minimal inline Save key strip (no Documents panel)

---

## 5. Upload & processing integration

1. Ensure server conversation (`POST /conversations`)  
2. `POST /documents/upload` with `scope=chat`  
3. Store returned document IDs in attachment state  
4. Poll `GET /documents/{id}/status` until `ready` or `failed`  
5. **Ready never shown from HTTP 200 alone**

---

## 6. Document-aware chat integration

When Ready attachments exist:

```json
{
  "document_ids": [<ids>],
  "conversation_id": "<uuid>",
  "mode": "ask"
}
```

When none Ready: firm chat payload unchanged (no document mode).

If any attachment still processing/uploading: **send blocked** with clear message.

Failed attachments are not included in `document_ids`.

---

## 7. Attachment removal

| Action | Behavior |
|---|---|
| × on chip | Remove from **current chat context** only |
| “Delete from server…” | Confirm → `DELETE /documents/{id}` |

---

## 8. Browser / API E2E results

### Executed — PASS

| Test | Result |
|---|---|
| Upload PDF (API) | Pass |
| Status → Ready | Pass |
| Chat with `document_ids` + `mode=ask` | Pass |
| Answer grounded (`INV-D8-998877`, `42750`) | Pass |
| `answer_source=uploaded_documents` | Pass |
| Firm chat without attachments | Pass (`route=professional`) |
| `invoice_rag_chunks` points | **141156** unchanged |
| Upload collection isolated (`ca_agent_uploads`) | Pass (8 points after tests) |
| Browser: Documents nav removed | Pass |
| Browser: paperclip + inline API key | Pass |
| Browser: existing chat history/answer | Pass |
| Reject EXE / oversize (prior DI validation + frontend limits) | Pass (validation layer; see D7/D8 smoke) |

Artifact: `evaluation_results/d8_attachment_chat/e2e_results.json`

Example grounded answer:

> The invoice number is INV-D8-998877 and the total amount payable is INR 42750.00 (d8_sample_invoice.pdf p.1).

### Not fully automated in browser (not marked PASS)

| Test | Note |
|---|---|
| Native paperclip file picker → UI progress → Ready | Requires saving API key in UI + OS file dialog |
| Multiple attachments via UI | API multi-file supported; UI path not exercised in browser harness |
| Browser refresh attachment restore | Attachments are session UI state (not rehydrated) — limitation |
| Ownership isolation UI | Backend enforced; cross-user UI not exercised here |
| DOCX/XLSX/CSV via browser picker | API covered previously; browser picker not driven |

---

## 9. Regression

| Suite | Result |
|---|---|
| D4–D6 + citations + calc + DI bootstrap/encrypted PDF | **93 passed** |

---

## 10. Security / isolation

| Check | Result |
|---|---|
| Firm collection untouched | `invoice_rag_chunks` = **141156** |
| Uploads in `ca_agent_uploads` | Yes |
| No firm corpus / `D:\data` writes | Frontend-only |
| Ownership | Unchanged backend `require_*` paths |
| Credentials | Not logged; key in `sessionStorage` only |

---

## 11. Screenshots

`reports/d8_screenshots/` — chat-native UI without Documents navigation; paperclip + inline API key prompt.

---

## 12. Remaining limitations

1. Attachment chips are **in-memory for the current chat session** — browser refresh clears them (server docs remain; re-attach or re-select not auto-restored).  
2. Browser file-picker E2E not automated end-to-end in this run.  
3. `DocumentsPanel.tsx` file still in repo but unused.  
4. Rebuild frontend image for durable deploy (`VITE_API_URL=/api`); current validation used hot-copied `dist`.

---

## Acceptance criterion

**Met (API + UI chrome):** Open CA Agent → attach/upload (API-verified) → Ready → ask → document-grounded answer with citation, inside chat, with firm RAG preserved and Documents dashboard removed.

**Manual follow-up:** Save API key in the inline prompt, attach a real PDF via paperclip once to confirm progress UI in browser.
