"""D6.2 Phase-1 read-only probes (corpus, indexes, EXPLAIN, domain hints)."""

from __future__ import annotations

import json
import time

from sqlalchemy import text

from app.db import SessionLocal
from app.domain_intelligence.pipeline import build_domain_context
from app.ingest.query_rewrite import expand_retrieval_query
from app.ingest.retrieve import (
    _fts_query_text,
    _postgres_fts_hits,
    get_last_retrieval_debug,
    search_chunks,
)


def main() -> None:
    out: dict = {}
    s = SessionLocal()

    out["chunk_count"] = s.execute(text("SELECT COUNT(*) FROM document_chunks")).scalar()
    out["embedded_docs"] = s.execute(
        text("SELECT COUNT(*) FROM documents WHERE ingest_status='embedded'")
    ).scalar()

    coverage = {}
    coverage["paths_audit_tax"] = s.execute(
        text(
            "SELECT COUNT(*) FROM documents WHERE ingest_status='embedded' "
            "AND relative_path ILIKE '%Audit_Tax%'"
        )
    ).scalar()
    coverage["paths_cgst"] = s.execute(
        text(
            "SELECT COUNT(*) FROM documents WHERE ingest_status='embedded' "
            "AND (relative_path ILIKE '%CGST%' OR relative_path ILIKE '%cgst%')"
        )
    ).scalar()
    coverage["paths_bank_gn"] = s.execute(
        text(
            "SELECT COUNT(*) FROM documents WHERE ingest_status='embedded' "
            "AND relative_path ILIKE '%Audit of Banks%'"
        )
    ).scalar()
    coverage["chunks_section16_itc"] = s.execute(
        text(
            """
            SELECT COUNT(DISTINCT c.id) FROM document_chunks c
            JOIN documents d ON d.id=c.document_id
            WHERE d.ingest_status='embedded'
              AND c.text ILIKE '%Section 16%'
              AND (c.text ILIKE '%Input Tax%' OR c.text ILIKE '%input tax credit%'
                   OR c.text ILIKE '% ITC %' OR c.text ILIKE 'ITC %')
            """
        )
    ).scalar()
    coverage["chunks_rule_46"] = s.execute(
        text(
            """
            SELECT COUNT(DISTINCT c.id) FROM document_chunks c
            JOIN documents d ON d.id=c.document_id
            WHERE d.ingest_status='embedded'
              AND (c.text ILIKE '%Rule 46%' OR c.text ILIKE '%rule 46%')
              AND (c.text ILIKE '%tax invoice%' OR c.text ILIKE '%Tax Invoice%'
                   OR c.text ILIKE '%GSTIN%')
            """
        )
    ).scalar()
    coverage["chunks_rule46_in_bank_gn"] = s.execute(
        text(
            """
            SELECT COUNT(*) FROM document_chunks c
            JOIN documents d ON d.id=c.document_id
            WHERE d.ingest_status='embedded'
              AND d.relative_path ILIKE '%Audit of Banks%'
              AND c.text ILIKE '%Rule 46%'
            """
        )
    ).scalar()
    coverage["chunks_section16_in_bank_gn"] = s.execute(
        text(
            """
            SELECT COUNT(*) FROM document_chunks c
            JOIN documents d ON d.id=c.document_id
            WHERE d.ingest_status='embedded'
              AND d.relative_path ILIKE '%Audit of Banks%'
              AND c.text ILIKE '%Section 16%'
            """
        )
    ).scalar()
    out["coverage"] = coverage

    sample_paths = s.execute(
        text(
            """
            SELECT relative_path, doc_type FROM documents
            WHERE ingest_status='embedded'
              AND (
                relative_path ILIKE '%Audit_Tax%'
                OR relative_path ILIKE '%CGST%'
                OR relative_path ILIKE '%gst%'
                OR relative_path ILIKE '%Rule%'
                OR relative_path ILIKE '%ITC%'
              )
            ORDER BY relative_path
            LIMIT 50
            """
        )
    ).mappings().all()
    out["sample_gstish_paths"] = [
        {"path": r["relative_path"], "doc_type": r["doc_type"]} for r in sample_paths
    ]

    # Best candidate evidence for labels
    s16 = s.execute(
        text(
            """
            SELECT d.relative_path, c.page_number, left(c.text, 180) AS preview
            FROM document_chunks c
            JOIN documents d ON d.id=c.document_id
            WHERE d.ingest_status='embedded'
              AND c.text ILIKE '%Section 16%'
              AND c.text ILIKE '%Input Tax Credit%'
              AND d.relative_path NOT ILIKE '%Audit of Banks%'
            ORDER BY
              CASE WHEN d.relative_path ILIKE '%Audit_Tax%' THEN 0
                   WHEN d.relative_path ILIKE '%CGST%' THEN 1
                   WHEN d.relative_path ILIKE '%GST%' THEN 2
                   ELSE 3 END,
              c.page_number
            LIMIT 8
            """
        )
    ).mappings().all()
    out["evidence_section16"] = [dict(r) for r in s16]

    r46 = s.execute(
        text(
            """
            SELECT d.relative_path, c.page_number, left(c.text, 180) AS preview
            FROM document_chunks c
            JOIN documents d ON d.id=c.document_id
            WHERE d.ingest_status='embedded'
              AND c.text ILIKE '%Rule 46%'
              AND (c.text ILIKE '%tax invoice%' OR c.text ILIKE '%Tax invoice%')
              AND d.relative_path NOT ILIKE '%Audit of Banks%'
            ORDER BY
              CASE WHEN d.relative_path ILIKE '%Audit_Tax%' THEN 0
                   WHEN d.relative_path ILIKE '%CGST%' THEN 1
                   WHEN d.relative_path ILIKE '%GST%' OR d.relative_path ILIKE '%Rule%' THEN 2
                   ELSE 3 END,
              c.page_number
            LIMIT 8
            """
        )
    ).mappings().all()
    out["evidence_rule46"] = [dict(r) for r in r46]

    out["indexes_document_chunks"] = [
        dict(r)
        for r in s.execute(
            text(
                "SELECT indexname, indexdef FROM pg_indexes "
                "WHERE tablename='document_chunks'"
            )
        ).mappings().all()
    ]

    # EXPLAIN (no ANALYZE first for safety; then ANALYZE once)
    fts_q = _fts_query_text(
        "Explain ITC eligibility under section 16",
        "Explain ITC eligibility under section 16",
    )
    out["fts_query_itc"] = fts_q
    plan = s.execute(
        text(
            """
            EXPLAIN (FORMAT JSON)
            SELECT c.id,
                   ts_rank(to_tsvector('english', coalesce(c.text, '')),
                           plainto_tsquery('english', :q)) AS rank
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.ingest_status = 'embedded'
              AND to_tsvector('english', coalesce(c.text, ''))
                  @@ plainto_tsquery('english', :q)
            ORDER BY rank DESC
            LIMIT 30
            """
        ),
        {"q": fts_q},
    ).scalar()
    out["explain_fts"] = plan

    t0 = time.perf_counter()
    plan_a = s.execute(
        text(
            """
            EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
            SELECT c.id,
                   ts_rank(to_tsvector('english', coalesce(c.text, '')),
                           plainto_tsquery('english', :q)) AS rank
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.ingest_status = 'embedded'
              AND to_tsvector('english', coalesce(c.text, ''))
                  @@ plainto_tsquery('english', :q)
            ORDER BY rank DESC
            LIMIT 30
            """
        ),
        {"q": fts_q},
    ).scalar()
    out["explain_analyze_fts_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    out["explain_analyze_fts"] = plan_a

    # Domain + retrieval for failure queries
    failure_qs = [
        "Explain ITC eligibility under section 16 with firm document support if available.",
        "What are the mandatory fields on a GST tax invoice under Rule 46?",
    ]
    retrieval = []
    for q in failure_qs:
        ctx = build_domain_context(q, history=None, enabled=True)
        hints = ctx.applied_retrieval_hints
        rewrite = expand_retrieval_query(
            q,
            domain_search_terms=list(hints.search_terms or []),
            topic_id=ctx.topic_id,
        )
        t1 = time.perf_counter()
        hits = search_chunks(
            q,
            limit=5,
            topic_id=ctx.topic_id,
            preferred_doc_types=list(hints.preferred_doc_types or []),
            excluded_doc_types=list(hints.excluded_doc_types or []),
            path_boost_substrings=list(hints.path_boost_substrings or []),
            path_ban_substrings=list(hints.path_ban_substrings or []),
            domain_search_terms=list(hints.search_terms or []),
        )
        dbg = get_last_retrieval_debug() or {}
        retrieval.append(
            {
                "question": q,
                "domain_id": ctx.domain_id,
                "topic_id": ctx.topic_id,
                "resolution_status": getattr(ctx, "resolution_status", None)
                or getattr(getattr(ctx, "resolution", None), "resolution_status", None),
                "hints": {
                    "preferred_doc_types": hints.preferred_doc_types,
                    "excluded_doc_types": hints.excluded_doc_types,
                    "path_ban_substrings": hints.path_ban_substrings,
                    "path_boost_substrings": hints.path_boost_substrings,
                    "search_terms": hints.search_terms,
                    "applied": hints.applied,
                },
                "rewrite": rewrite,
                "latency_ms": round((time.perf_counter() - t1) * 1000, 2),
                "strategy": dbg.get("retrieval_strategy"),
                "timings_ms": dbg.get("timings_ms"),
                "top": [
                    {
                        "path": h.get("relative_path"),
                        "page": h.get("page_number"),
                        "score": h.get("score"),
                        "doc_type": h.get("doc_type"),
                        "preview": (h.get("text") or "")[:140],
                    }
                    for h in hits[:5]
                ],
                "fts_only_top": [
                    {
                        "path": h.get("relative_path"),
                        "score": h.get("score"),
                        "preview": (h.get("text") or "")[:100],
                    }
                    for h in _postgres_fts_hits(q, original_query=q, limit=5)[:5]
                ],
            }
        )
    out["failure_query_trace"] = retrieval
    s.close()
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
