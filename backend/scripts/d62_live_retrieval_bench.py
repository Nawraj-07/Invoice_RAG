"""D6.2 live A/B/C retrieval bench (read-only; run inside api container).

Pipelines:
  A baseline_dense_fts_merge — RRF off, rewrite off
  B d6_rrf_query_rewrite — RRF on, rewrite on (pre-D6.2 flags)
  C d62_optimized — current code path (RRF+rewrite+D6.2 filters/FTS)

Usage:
  PYTHONPATH=/app python /tmp/d62_live_retrieval_bench.py --out /tmp/d62_live_bench
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import settings
from app.domain_intelligence.loader import clear_pack_cache
from app.domain_intelligence.pipeline import build_domain_context
from app.evaluation.dataset_loader import load_dataset
from app.evaluation.metrics import hit_at_k, mrr, precision_at_k
from app.ingest.retrieve import get_last_retrieval_debug, search_chunks


def _agg(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0}
    out: dict = {"n": len(rows)}
    for k in ("hit@1", "hit@3", "hit@5", "mrr", "precision@3", "latency_ms"):
        vals = [float(r[k]) for r in rows if r.get(k) is not None]
        if not vals:
            continue
        out[k] = round(statistics.mean(vals), 4)
        if k == "latency_ms":
            out["latency_ms_p50"] = round(statistics.median(vals), 2)
            out["latency_ms_p95"] = round(
                sorted(vals)[max(0, int(0.95 * (len(vals) - 1)))], 2
            )
            out["latency_ms_max"] = round(max(vals), 2)
    out["pass_rate_hit@3"] = round(
        sum(1 for r in rows if r.get("passed_hit@3")) / len(rows), 4
    )
    # Component timings
    for key in ("embed_ms", "dense_ms", "fts_ms", "rerank_ms"):
        vals = [
            float((r.get("timings_ms") or {}).get(key) or 0)
            for r in rows
            if (r.get("timings_ms") or {}).get(key) is not None
        ]
        if vals:
            out[f"avg_{key}"] = round(statistics.mean(vals), 2)
    return out


def _run_case(case) -> dict:
    ctx = build_domain_context(case.question, history=None, enabled=True)
    hints = ctx.applied_retrieval_hints
    t0 = time.perf_counter()
    hits = search_chunks(
        case.question,
        limit=5,
        topic_id=ctx.topic_id,
        preferred_doc_types=list(hints.preferred_doc_types or []),
        excluded_doc_types=list(hints.excluded_doc_types or []),
        path_boost_substrings=list(hints.path_boost_substrings or []),
        path_ban_substrings=list(hints.path_ban_substrings or []),
        domain_search_terms=list(hints.search_terms or []),
    )
    latency = round((time.perf_counter() - t0) * 1000, 2)
    dbg = get_last_retrieval_debug() or {}
    paths = [str(h.get("relative_path") or "") for h in hits]
    row = {
        "case_id": case.id,
        "question": case.question,
        "expected_domain": case.expected_domain,
        "expected_topic": case.expected_topic,
        "labelled": bool(case.labelled_retrieval and case.expected_path_substr),
        "tags": list(case.tags or []),
        "domain_id": ctx.domain_id,
        "topic_id": ctx.topic_id,
        "latency_ms": latency,
        "strategy": dbg.get("retrieval_strategy"),
        "timings_ms": dbg.get("timings_ms") or {},
        "top_paths": paths[:5],
        "notes": case.notes,
    }
    if row["labelled"]:
        rel = case.expected_path_substr
        row.update(
            {
                "hit@1": hit_at_k(paths, rel, 1),
                "hit@3": hit_at_k(paths, rel, 3),
                "hit@5": hit_at_k(paths, rel, 5),
                "mrr": mrr(paths, rel),
                "precision@3": precision_at_k(paths, rel, 3),
                "passed_hit@3": hit_at_k(paths, rel, 3) >= 1.0,
                "expected_path_substr": rel,
            }
        )
    else:
        row["skip_reason"] = (
            "coverage_gap"
            if "coverage_gap" in (case.tags or [])
            else "unlabelled_relevance"
        )
    return row


def _pipeline(name: str, *, rrf: bool, rewrite: bool, cases) -> dict:
    settings.HYBRID_RRF_ENABLED = rrf
    settings.QUERY_REWRITE_ENABLED = rewrite
    settings.HYBRID_FTS_ENABLED = True
    clear_pack_cache()

    # Warm-up (excluded from metrics)
    if cases:
        _run_case(cases[0])

    labelled = []
    skipped = []
    failures = []
    for case in cases:
        if case.evaluation_type != "retrieval":
            continue
        row = _run_case(case)
        if not row.get("labelled"):
            skipped.append(row)
            continue
        labelled.append(row)
        if not row.get("passed_hit@3"):
            failures.append(
                {
                    "case_id": row["case_id"],
                    "question": row["question"],
                    "hit@1": row.get("hit@1"),
                    "hit@3": row.get("hit@3"),
                    "top_paths": row.get("top_paths"),
                }
            )
    return {
        "pipeline": name,
        "config": {
            "HYBRID_FTS_ENABLED": True,
            "HYBRID_RRF_ENABLED": rrf,
            "QUERY_REWRITE_ENABLED": rewrite,
        },
        "labelled_aggregate": _agg(labelled),
        "labelled_cases": labelled,
        "skipped_cases": [
            {
                "case_id": r["case_id"],
                "skip_reason": r.get("skip_reason"),
                "top_paths": r.get("top_paths"),
                "tags": r.get("tags"),
            }
            for r in skipped
        ],
        "failures": failures,
        "skipped_n": len(skipped),
        "labelled_n": len(labelled),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="/tmp/d62_live_bench")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    from qdrant_client import QdrantClient

    client = QdrantClient(url=settings.QDRANT_URL)
    info = client.get_collection(settings.QDRANT_COLLECTION)
    cases = load_dataset("retrieval_cases")

    orig = (
        settings.HYBRID_RRF_ENABLED,
        settings.QUERY_REWRITE_ENABLED,
        settings.HYBRID_FTS_ENABLED,
    )
    try:
        # A and B simulate prior fusion settings on *current* code (filters/FTS
        # builder already D6.2). True pre-D6.2 binary is not in this image.
        pipe_a = _pipeline(
            "A_baseline_merge_flags", rrf=False, rewrite=False, cases=cases
        )
        pipe_b = _pipeline(
            "B_d6_rrf_rewrite_flags", rrf=True, rewrite=True, cases=cases
        )
        pipe_c = _pipeline(
            "C_d62_optimized", rrf=True, rewrite=True, cases=cases
        )
    finally:
        settings.HYBRID_RRF_ENABLED = orig[0]
        settings.QUERY_REWRITE_ENABLED = orig[1]
        settings.HYBRID_FTS_ENABLED = orig[2]

    report = {
        "run_id": f"d62_live_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scope": "D6.2 Retrieval Precision & Latency",
        "connectivity": {
            "qdrant_url": settings.QDRANT_URL,
            "collection": settings.QDRANT_COLLECTION,
            "points": info.points_count,
            "status": str(info.status),
        },
        "dataset_version": "d62_v1",
        "case_total": len(cases),
        "note": (
            "Pipelines A/B toggle RRF/rewrite flags on the D6.2 code build; "
            "they are not a frozen pre-D6.2 binary. Labelled metrics only."
        ),
        "pipeline_A": pipe_a,
        "pipeline_B": pipe_b,
        "pipeline_C": pipe_c,
        "comparison": {
            "A": pipe_a["labelled_aggregate"],
            "B": pipe_b["labelled_aggregate"],
            "C": pipe_c["labelled_aggregate"],
        },
    }
    (out / "d62_live_benchmark.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "run_id": report["run_id"],
                "labelled_n": pipe_c["labelled_n"],
                "skipped_n": pipe_c["skipped_n"],
                "comparison": report["comparison"],
                "failures_C": pipe_c["failures"],
            },
            indent=2,
            default=str,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
