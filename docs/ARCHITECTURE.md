# Architecture (stub)

Full architecture was approved 2026-11-19 (Phase 0).

**Stack:** React+Vite+TS · FastAPI · LangChain · OpenAI · Qdrant · PostgreSQL · Redis+Celery · Docker Compose  

**Data:** `DATA_ROOT=D:\data` (outside git)  

**Principle:** originals → Postgres registry → processed text → Qdrant vectors → grounded chat answers.

See also: `DATA_INVENTORY.md`, `LEARNING.md`, and the mentorship plan in Cursor.
