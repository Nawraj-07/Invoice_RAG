# D8.2 — Image Attachments & Vision-Based Chat Report

**Date:** 2026-11-26  
**Project:** Invoice_RAG / CA_AGENT  
**Working directory:** `D:\workspace\INVOICE_RAG`

---

## Final verdict: **PASS**

Chat-native image upload (JPG/JPEG/PNG/WEBP) reaches **Ready**, and `/chat` with `document_ids` + `mode=ask` answers via **OpenAI multimodal vision** (`gpt-4o-mini`), citing the image filename. Firm corpus untouched (`invoice_rag_chunks` still **141,156** points). PDF/DOCX/XLSX/CSV and ownership isolation remain in place.

Live verify (2026-11-26): uploaded `d82_invoice.png` → Ready → asked for invoice number + GSTIN → answer contained **INV-D82-7788** and **27ABCDE1234F1Z5** with `vision_used=true`, `answer_source=uploaded_documents`.

---

## 1. Files and services changed

| File | Change |
|---|---|
| `backend/app/core/config.py` | `VISION_MODEL`, `VISION_MAX_IMAGES_PER_REQUEST`, image pixel/edge limits |
| `backend/app/document_intelligence/vision.py` | **New** — multimodal ask (`image_url` data URLs), OCR notes, multi-image |
| `backend/app/document_intelligence/validation.py` | WEBP magic + MIME; Pillow decode / bomb / dimension guards |
| `backend/app/document_intelligence/extract.py` | `.webp` extraction path |
| `backend/app/document_intelligence/pipeline.py` | Empty-OCR images get a synthetic marker chunk → **Ready** (vision chat) |
| `backend/app/document_intelligence/analysis.py` | Image-only → vision; mixed PDF/Office + image → text RAG + vision merge |
| `backend/app/main.py` | Chat response surfaces `vision_used` / `vision_model` |
| `frontend/src/uploadConfig.ts` | WEBP; image helpers; `PICKER_ACCEPT` includes images |
| `frontend/src/components/AttachmentButton.tsx` | Picker advertises PDF/Office + JPG/JPEG/PNG/WEBP |
| `frontend/src/components/AttachmentPreview.tsx` | Local blob thumbnail previews |
| `frontend/src/App.tsx` | Create/revoke blob URLs for image thumbs (no private storage URLs) |
| `frontend/src/styles.css` | `.attach-thumb` |
| `backend/tests/test_document_intelligence_images.py` | **New** upload + mixed ask tests |
| `backend/tests/test_document_intelligence_vision.py` | **New** vision payload / multi-image / unreadable honesty mocks |
| `backend/scripts/_d82_live_verify.py` | One-shot live upload→Ready→ask helper |

**Services rebuilt/restarted:** `api`, `worker`, `beat`, `frontend`. Postgres / Qdrant / Redis / ClamAV left running (no volume reset).

**Alembic:** not required (no schema change).

---

## 2. Supported image formats

| Format | Status |
|---|---|
| JPG / JPEG | Accepted |
| PNG | Accepted |
| WEBP | Accepted |
| PDF, DOCX, XLSX, CSV | Unchanged |
| SVG, GIF, EXE, ZIP, macros | Rejected |

---

## 3. Upload limits (frontend + backend)

| Limit | Value |
|---|---|
| Max per file | **25 MB** |
| Max files per batch | **10** |
| Max combined batch | **100 MB** |

Backend enforces via `validate_upload` / `validate_batch_limits`; frontend mirrors in `uploadConfig.ts`.

---

## 4. Security validations

- Extension allowlist + deny list  
- Declared MIME mismatch rejected for images (client MIME not trusted as sole signal)  
- Magic-byte checks (JPEG / PNG / WEBP / TIFF)  
- Pillow `verify` + `load` decode; `Image.MAX_IMAGE_PIXELS` decompression-bomb guard  
- Max edge `UPLOAD_MAX_IMAGE_EDGE` (10,000 px); max pixels `UPLOAD_MAX_IMAGE_PIXELS` (40M)  
- Existing ClamAV scan in processing pipeline  
- Private storage under upload root; ownership via existing `require_document_access`  
- Thumbnails use **local `blob:` URLs only** — never private disk/storage URLs  
- Remove-from-composer does **not** delete server file; server delete still requires confirm  

---

## 5. Vision model and configuration

| Setting | Value |
|---|---|
| `CHAT_MODEL` | `gpt-4o-mini` (multimodal) |
| `VISION_MODEL` | `gpt-4o-mini` (overridable via env) |
| `VISION_MAX_IMAGES_PER_REQUEST` | 10 |
| `VISION_MAX_EDGE_PX` | 2048 (downscale before API) |

API key stays server-side (`OPENAI_API_KEY`). Browser never receives the key.

---

## 6. How image content reaches the chatbot

1. User attaches image in chat (paperclip / DnD).  
2. `POST /documents/upload` validates + stores; Celery processes (scan → extract/OCR → chunk/embed into **`ca_agent_uploads`** only).  
3. Empty OCR still marks **Ready** with a synthetic marker chunk so vision can run.  
4. User asks; UI sends `document_ids` + `mode: "ask"` + `dry_run: false`.  
5. `run_document_mode` detects image docs → `answer_from_images`:
   - Loads authorized file from private storage  
   - Builds `data:image/jpeg;base64,...` parts (not filename-only placeholders)  
   - Includes OCR text when present as auxiliary evidence  
   - Calls `VISION_MODEL` with multimodal user content  
6. Answer cites image filename(s); mixed PDF+image merges text-RAG and vision sections.

---

## 7. Test results (executed)

### Automated (`pytest`)

```
tests/test_document_intelligence_images.py
tests/test_document_intelligence_vision.py
tests/test_document_intelligence_validation.py
tests/test_document_intelligence_access.py
tests/test_document_intelligence_qdrant.py
→ 34 passed
```

Coverage includes: JPG/JPEG/PNG/WEBP accept; invalid/fake extension; MIME mismatch; oversized; batch count/size; SVG/GIF reject; vision sends real `image_url` data URLs; multi-image; unreadable honesty (mocked); image-only ask; PDF+image mixed; ownership filter + access tests; PDF still accepted.

### Live API verify

Script: `backend/scripts/_d82_live_verify.py`

| Step | Result |
|---|---|
| Health | OK — upload collection `ca_agent_uploads` |
| Upload PNG | Document id 22, status uploaded |
| Processing | Ready in ~4s |
| Ask (vision) | Invoice **INV-D82-7788**, GSTIN **27ABCDE1234F1Z5** |
| Flags | `vision_used=true`, `vision_model=gpt-4o-mini`, grounded |
| Firm vectors | `invoice_rag_chunks` = **141,156** (unchanged) |

---

## 8. Regression results

| Check | Result |
|---|---|
| Firm Qdrant collection untouched | **141,156** points |
| Upload vectors only in `ca_agent_uploads` | Yes (live image embedded there) |
| Ownership / ACL unit tests | Pass |
| Existing validation (exe/zip/pdf magic) | Pass |
| Router / answer suite | 28 passed; **1 pre-existing** failure in `test_source_and_page_metadata_preserved_for_multiple_hits` (unrelated to D8.2 vision/upload path; quality-validation source filtering) |
| D8 remove-from-chat vs confirm delete | Unchanged behavior preserved |
| No `D:\data` / volume / re-embed work | Confirmed |

---

## 9. Known limitations

- TIFF remains backend-allowed for processing but is **not** in the chat paperclip picker (primary formats: PDF/Office + JPG/PNG/WEBP).  
- Vision quality depends on image sharpness/resolution; unreadable content should be refused honestly by the model prompt.  
- OCR (Paddle) is optional assistance; layouts/stamps rely on vision.  
- `ChatRequest.dry_run` still defaults to `true` on the API; the UI always sends `dry_run: false` for Send.  
- Pre-existing firm-answer unit test failure noted above (not introduced by D8.2).

---

## 10. Manual testing instructions

**URLs**

- Frontend: http://127.0.0.1:8080  
- Backend: http://127.0.0.1:8000  

**UI path**

1. Open http://127.0.0.1:8080 (New chat).  
2. Paperclip → select a JPG/PNG/WEBP invoice photo (or drag-and-drop). Confirm picker lists image types.  
3. Wait for thumbnail + **Ready** status.  
4. Ask e.g. “What is the invoice number?”  
5. Confirm answer cites the image filename and matches visible text.  
6. Optionally attach a PDF + image together and ask a combined question.  
7. Remove attachment from composer (×) — server file must remain until “Delete from server…”.  

**API path (optional)**

```powershell
cd D:\workspace\INVOICE_RAG\backend
python scripts\_d82_live_verify.py
```

Expect `LIVE_VERIFY_PASS` and grounded invoice/GSTIN values.

**Mixed / negative checks**

- Fake `.png` bytes → upload 400  
- SVG/GIF → rejected in picker and backend  
- Ask while still Processing → UI blocks send  

---

## 11. Infrastructure protection checklist

| Constraint | Status |
|---|---|
| Do not modify `D:\data` | Honored |
| Do not reset Docker volumes / Postgres / Qdrant | Honored |
| Do not modify / re-embed `invoice_rag_chunks` | Honored (141,156 intact) |
| Client uploads only in `ca_agent_uploads` | Honored |
| ClamAV not weakened | Honored |
| Alembic only if needed | Not used |

---

## 12. D9

**Not started** — D9 Structured Document Intelligence is out of scope for this task.
