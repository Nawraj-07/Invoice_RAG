-- D6.3 FTS optimization: stored tsvector + GIN index on document_chunks.
-- Safe additive migration. Does NOT drop tables or existing indexes.
-- Run inside Postgres (invoice_rag). May take several minutes on ~140k rows.

BEGIN;

-- Stored search vector (PG12+). Recomputes on text UPDATE automatically.
ALTER TABLE document_chunks
  ADD COLUMN IF NOT EXISTS search_tsv tsvector
  GENERATED ALWAYS AS (to_tsvector('english', coalesce(text, ''))) STORED;

COMMIT;

-- CONCURRENTLY cannot run inside a transaction block.
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_document_chunks_search_tsv
  ON document_chunks USING GIN (search_tsv);
