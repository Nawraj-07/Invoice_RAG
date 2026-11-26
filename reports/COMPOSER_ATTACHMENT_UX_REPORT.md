# Composer Attachment UX — ChatGPT-Style Chips

**Date:** 2026-11-26  
**Project:** Invoice_RAG / CA_AGENT  
**Scope:** Frontend-only layout change — attachments inside the message composer  

---

## Verdict: **PASS**

Uploaded files now appear as compact chips **inside** the composer border, directly above the question field. There is no separate “ATTACHMENTS” panel above the composer. Send still submits `document_ids` + conversation context; remove chip does not delete server files.

---

## What changed

| File | Change |
|---|---|
| `frontend/src/components/MessageComposer.tsx` | Attachments rendered inside `.composer-box`; input row is `.composer-row` |
| `frontend/src/components/AttachmentPreview.tsx` | Compact chip UI (`variant="inline"`): thumb/icon, name, size, status, × |
| `frontend/src/styles.css` | Chip layout, wrap, max-height scroll; composer flex column |
| `frontend/src/App.tsx` | Clear draft + composer attachments **only after successful send**; capture `docIdsForSend` before clear |

**Not changed:** upload APIs, Celery, OCR, Qdrant, ownership, modes, firm RAG, drag-and-drop.

---

## Layout

```
[ Composer container ]
  [ chip: thumb | name · size · Ready | ⋮ | × ]  ← wraps for multiple
  [ 📎 | Ask anything…                         | Preview | ➤ ]
```

- Paperclip still adds more files.  
- × removes from the current message only (server file kept).  
- ⋮ still offers explicit server delete (confirm).  
- Hint line shows ready count when attachments are present.

---

## Verification

### Build / tests
- `npm run build` (frontend) — success  
- Backend DI image/access tests — **20 passed**  
- Frontend rebuilt in Docker (`ca_agent_frontend`)

### Manual browser (http://127.0.0.1:8080)
1. Attached `mermaid-diagram.png` via paperclip path → chip appeared **inside** composer (no outer ATTACHMENTS card).  
2. Status progressed to **Ready** on the chip.  
3. Typed question in the same composer.  
4. Send → answer: invoice **INV-UX-1001**, source `mermaid-diagram.png`, `Uploaded Documents` / grounded.  
5. Composer text + chips cleared after success; server document not auto-deleted.

### Screenshots
- `reports/composer_ux_screenshots/composer-with-chip.png`  
- `reports/composer_ux_screenshots/composer-chip-ready.png`  

---

## Acceptance checklist

| # | Criterion | Status |
|---|---|---|
| 1 | No large separate ATTACHMENTS panel above composer | Pass |
| 2 | Files appear inside composer | Pass |
| 3 | Chips associated with the question | Pass |
| 4 | Multiple attachments wrap | Pass (CSS flex-wrap) |
| 5 | Image thumbnails | Pass |
| 6 | Processing / Ready status on chip | Pass |
| 7 | Remove chip ≠ server delete | Pass |
| 8 | Send includes question + document IDs | Pass (live grounded answer) |
| 9 | Document-specific answers work | Pass |
| 10 | Firm RAG without attachments | Pass (prior general answer in same session) |
| 11 | Upload / DnD / processing intact | Pass |

---

## How to re-check

1. Open http://127.0.0.1:8080  
2. Paperclip → image or PDF → wait for Ready chip inside the input box  
3. Ask a question → Send  
4. Confirm grounded uploaded-document answer; chips clear after send  
5. Confirm × only drops the chip; use ⋮ only when you intend server delete  
