"""D6.3 live labelled retrieval + FTS latency bench (inside api container)."""

from __future__ import annotations

import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from app.core.config import settings
from app.db import SessionLocal
from app.domain_intelligence.loader import clear_pack_cache
from app.domain_intelligence.pipeline import build_domain_context
from app.evaluation.dataset_loader import load_dataset
from app.evaluation.metrics import hit_at_k, mrr, precision_at_k
from app.ingest.retrieve import get_last_retrieval_debug, search_chunks


def main() -> None:
    clear_pack_cache()
    out = Path("/tmp/d63_live_bench")
    out.mkdir(parents=True, exist_ok=True)

    # SQL FTS microbench
    session = SessionLocal()
    q = "section 16 input tax credit"
    t0 = time.perf_counter()
    rows = session.execute(
        text(
            """
            SELECT c.id FROM document_chunks c
            WHERE c.search_tsv @@ plainto_tsquery('english', :q)
            ORDER BY ts_rank(c.search_tsv, plainto_tsquery('english', :q)) DESC
            LIMIT 30
            """
        ),
        {"q": q},
    ).all()
    sql_ms = round((time.perf_counter() - t0) * 1000, 2)
    session.close()

    cases = [
        c
        for c in load_dataset("retrieval_cases")
        if c.labelled_retrieval and c.expected_path_substr
    ]
    # warm-up
    if cases:
        search_chunks(cases[0].question, limit=3)

    labelled = []
    for case in cases:
        ctx = build_domain_context(case.question, enabled=True)
        h = ctx.applied_retrieval_hints
        t1 = time.perf_counter()
        hits = search_chunks(
            case.question,
            limit=5,
            topic_id=ctx.topic_id,
            preferred_doc_types=list(h.preferred_doc_types or []),
            excluded_doc_types=list(h.excluded_doc_types or []),
            path_boost_substrings=list(h.path_boost_substrings or []),
            path_ban_substrings=list(h.path_ban_substrings or []),
            domain_search_terms=list(h.search_terms or []),
        )
        latency = round((time.perf_counter() - t1) * 1000, 2)
        dbg = get_last_retrieval_debug() or {}
        paths = [str(x.get("relative_path") or "") for x in hits]
        rel = case.expected_path_substr
        labelled.append(
            {
                "case_id": case.id,
                "question": case.question,
                "tags": case.tags,
                "hit@1": hit_at_k(paths, rel, 1),
                "hit@3": hit_at_k(paths, rel, 3),
                "hit@5": hit_at_k(paths, rel, 5),
                "mrr": mrr(paths, rel),
                "precision@3": precision_at_k(paths, rel, 3),
                "passed_hit@3": hit_at_k(paths, rel, 3) >= 1.0,
                "latency_ms": latency,
                "timings_ms": dbg.get("timings_ms") or {},
                "strategy": dbg.get("retrieval_strategy"),
                "top_paths": paths[:5],
                "expected": rel,
            }
        )

    def agg(rows, key):
        vals = [float(r[key]) for r in rows if r.get(key) is not None]
        return round(statistics.mean(vals), 4) if vals else None

    d63_cases = [r for r in labelled if "d63" in (r.get("tags") or [])]
    report = {
        "run_id": f"d63_live_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        "sql_fts_microbench_ms": sql_ms,
        "sql_fts_hits": len(rows),
        "qdrant_collection": settings.QDRANT_COLLECTION,
        "labelled_n": len(labelled),
        "d63_new_labelled_n": len(d63_cases),
        "aggregate_all_labelled": {
            "hit@1": agg(labelled, "hit@1"),
            "hit@3": agg(labelled, "hit@3"),
            "mrr": agg(labelled, "mrr"),
            "latency_ms": agg(labelled, "latency_ms"),
            "avg_fts_ms": round(
                statistics.mean(
                    [
                        float((r.get("timings_ms") or {}).get("fts_ms") or 0)
                        for r in labelled
                    ]
                ),
                2,
            )
            if labelled
            else None,
            "pass_rate_hit@3": round(
                sum(1 for r in labelled if r.get("passed_hit@3")) / max(1, len(labelled)),
                4,
            ),
        },
        "aggregate_d63_new": {
            "hit@1": agg(d63_cases, "hit@1"),
            "hit@3": agg(d63_cases, "hit@3"),
            "mrr": agg(d63_cases, "mrr"),
            "latency_ms": agg(d63_cases, "latency_ms"),
        },
        "failures": [
            {
                "case_id": r["case_id"],
                "hit@3": r["hit@3"],
                "top_paths": r["top_paths"],
                "expected": r["expected"],
            }
            for r in labelled
            if not r.get("passed_hit@3")
        ],
        "cases": labelled,
    }
    (out / "d63_live_benchmark.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "run_id": report["run_id"],
                "sql_fts_microbench_ms": sql_ms,
                "aggregate_all_labelled": report["aggregate_all_labelled"],
                "aggregate_d63_new": report["aggregate_d63_new"],
                "failures": report["failures"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
