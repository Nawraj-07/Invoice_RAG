# UI Fix — Stationary Sidebar

**Date:** 2026-11-24  
**Scope:** Frontend layout/CSS only

## Root cause

The sidebar lived as a **normal grid/flow child** of `.shell` with `height: 100%`, while long conversations could grow the document and trigger **page-level vertical scrolling**. Because the sidebar was not viewport-fixed, it scrolled away with the chat.

Contributing issues:

1. No `overflow: hidden` on `html` / `body` / `#root` / `.shell`, so the whole app could scroll.
2. Desktop sidebar used flow layout, not `position: fixed`.
3. History used a brittle `max-height: calc(100vh - 220px)` instead of a flex child with `min-height: 0; overflow-y: auto`.
4. Composer `position: sticky` encouraged ambiguous nested scroll behaviour instead of a dedicated conversation scroller + fixed footer composer.

## Fix

- Pin sidebar: `position: fixed; top: 0; bottom: 0; height: 100dvh; overflow: hidden`.
- Offset main pane with `margin-left` matching sidebar width (collapsed/expanded).
- Sidebar flex column: header/footer `flex-shrink: 0`; history `flex: 1; min-height: 0; overflow-y: auto`.
- Lock shell/main to `100dvh` with `overflow: hidden`.
- Conversation list is the only chat scroll container (`overflow-y: auto`); composer is `flex-shrink: 0` at the bottom.
- Mobile drawer still `position: fixed`; main keeps `margin-left: 0`.

## Files changed

- `frontend/src/styles.css`
- `frontend/src/components/Sidebar.tsx` (header/history/footer structure for flex scrolling)
- `reports/UI_SIDEBAR_SCROLL_FIX.md`

## Verification

- Production build (`tsc -b && vite build`) succeeds.
- Manual checks: long conversation scroll should move only `.conversation-scroll`; sidebar branding/New chat/footer stay put; history list scrolls independently when many chats exist.

Backend / RAG / APIs: unchanged.
