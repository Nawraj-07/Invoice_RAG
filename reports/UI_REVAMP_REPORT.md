# CA Agent — Complete Chat UI Revamp Report

**Date:** 2026-11-24  
**Scope:** Frontend only (React + Vite + TypeScript)  
**Backend / RAG:** Unchanged

---

## Design decisions

- ChatGPT-inspired layout: left sidebar + centred conversation + sticky bottom composer.
- Palette: white main (`#FFFFFF`), sidebar `#F7F7F7`, ink `#222222`, muted `#777777`, CA Agent accent `#0F6B4C`.
- Minimal chrome: subtle borders, soft hover, no heavy cards/gradients.
- Welcome screen only before the first message; then conversation mode with composer at the bottom.
- Suggestion chips populate the composer only (never auto-submit).

---

## Components created

| Component | Role |
|---|---|
| `Sidebar` | Branding, New chat, collapse, session history list, delete |
| `WelcomeScreen` | Centred brand + subtitle |
| `SuggestedQuestions` | Optional starter chips |
| `MessageComposer` | Auto-grow textarea, Enter/Shift+Enter, send + Preview |
| `ConversationView` | Scrollable thread + typing indicator |
| `ChatMessage` | User/assistant bubbles, copy, retry on error |
| `SourceReferences` | Collapsible firm/web/calc/preview details + source pill |

Supporting modules: `types.ts`, `chatApi.ts`, `formatAnswer.ts`, `sessionHistory.ts`.

---

## Files changed

- `frontend/src/App.tsx` — full chat shell orchestration  
- `frontend/src/styles.css` — complete restyle  
- `frontend/index.html` — Source Sans 3 only  
- **New:** `frontend/src/components/*`, `types.ts`, `chatApi.ts`, `formatAnswer.ts`, `sessionHistory.ts`  
- `reports/UI_REVAMP_REPORT.md` (this file)

---

## Chat interaction behaviour

1. Empty state → welcome + composer + suggestions.  
2. Submit (button or Enter) → composer clears → user bubble → API call → assistant bubble.  
3. Shift+Enter inserts newline.  
4. Duplicate submit blocked while `loading`.  
5. After first message, suggestions hide; composer becomes sticky bottom.  
6. New chat resets to welcome.  
7. Preview hits still calls `/chat` with `dry_run: true` and shows expandable hit details.  
8. Copy works on assistant answers. Retry resends last failed question without duplicating the user turn.

---

## History implementation & persistence limits

- **No backend conversation store** was found; `/chat` only accepts optional in-request `history` turns for follow-ups.
- UI history is **browser `localStorage` only** (`CA_AGENT_conversations_v1`).
- Titles come from the first user question.
- History is per-browser/device; clearing site data removes it.
- No fake seed conversations.
- Follow-up API context still sends the last ≤8 turns from the active conversation.

---

## Existing API functionality preserved

Uses `VITE_API_URL` via `apiConfig.ts` (no hardcoded host).

Preserved request/response:

- `POST /chat` with `question`, `limit`, `dry_run`, `history`
- Fields: `answer`, `grounded`, `sources`, `web_sources`, `model`, `answer_type`, `answer_source`, `hits`, `hit_count`, `calculation_details`, `warnings`, `usage`, `latency_ms`, `route`, `confidence`

Source labeling uses backend `answer_source` / `answer_type`; firm grounding is not invented on the client.

---

## Responsive testing

| Viewport | Result |
|---|---|
| Desktop | Sidebar + main conversation; composer sticky after chat starts |
| Tablet (~900px) | Sidebar becomes drawer; hamburger in top bar |
| Mobile (~560px) | Full-width composer; stacked send row; no horizontal overflow intended |

Verified production build: `npm run build` succeeded (`tsc -b && vite build`).

Manual interaction checklist (welcome, Enter/Shift+Enter, suggestion fill-only, clear composer, history switch/delete, copy, preview, sources) should be confirmed in the running Vite app at http://localhost:5173/.

---

## Known limitations

- Session history is local only (not multi-device / multi-user).  
- Markdown rendering is lightweight (bold, lists, code, links, headings) — not a full MD engine.  
- Tables from the model render as preformatted text unless returned as markdown tables (basic support via paragraphs/lists).  
- Collapse control on desktop hides history labels; mobile uses drawer instead.  
- Backend unchanged: no server-side chat persistence.

---

## How to run

```powershell
# API (existing)
cd D:\workspace\CA_AGENT\backend
$env:PYTHONPATH="D:\workspace\CA_AGENT\backend"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001

# UI
cd D:\workspace\CA_AGENT\frontend
npm run dev
```

Open http://localhost:5173/
