-- Rollback D6.3 FTS GIN / search_tsv (safe; does not touch document rows).

DROP INDEX CONCURRENTLY IF EXISTS ix_document_chunks_search_tsv;

ALTER TABLE document_chunks
  DROP COLUMN IF EXISTS search_tsv;
