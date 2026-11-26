"""D6.1 controlled live retrieval validation (read-only).

Runs against the existing invoice_rag_chunks collection from inside Compose.
Does NOT re-index, re-embed, alter schemas, collections, Docker, or D:\\data.

Compares:
  - baseline: dense + Postgres FTS merge (HYBRID_RRF_ENABLED=false, QUERY_REWRITE=false)
  - d6_rrf:   RRF + query rewrite (current D6 defaults)

Usage (inside api container):
  python /tmp/d61_live_retrieval_validation.py --out /tmp/d61_live_bench
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from app.chat.citations import claim_supports_hit, validate_claim_citations
from app.core.config import settings
from app.evaluation.dataset_loader import load_dataset
from app.evaluation.metrics import hit_at_k, mrr, precision_at_k
from app.ingest.retrieve import get_last_retrieval_debug, search_chunks


# Extra CA-related observability queries (no Hit@K claims without labels).
CA_OBSERVABILITY_QUERIES = [
    "Who is the vendor / seller on the Hans Sumitron invoice?",
    "What is the taxable / subtotal amount on the Hans Sumitron invoice?",
    "Explain ITC eligibility under section 16 with firm document support if available.",
    "State the main tax audit rules under section 44AB.",
    "What are the mandatory fields on a GST tax invoice under Rule 46?",
]


def _paths(hits: list[dict]) -> list[str]:
    return [str(h.get("relative_path") or "") for h in hits]


def _run_search(question: str, *, limit: int = 5) -> dict:
    t0 = time.perf_counter()
    hits = search_chunks(question, limit=limit)
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    debug = get_last_retrieval_debug() or {}
    return {
        "hits": hits,
        "paths": _paths(hits),
        "latency_ms": latency_ms,
        "strategy": debug.get("retrieval_strategy") or debug.get("strategy"),
        "hybrid_rrf_enabled": debug.get("hybrid_rrf_enabled"),
        "hybrid_fts_enabled": debug.get("hybrid_fts_enabled"),
        "timings_ms": debug.get("timings_ms") or {},
        "fallback": debug.get("fallback") or debug.get("fallback_reason"),
        "query_rewrite": debug.get("query_rewrite")
        or debug.get("expanded_query")
        or debug.get("embed_query"),
        "original_question": debug.get("original_question") or question,
        "top_preview": [
            {
                "relative_path": h.get("relative_path"),
                "page_number": h.get("page_number"),
                "score": h.get("score"),
                "chunk_id": h.get("chunk_id"),
                "preview": (h.get("text") or "")[:120],
            }
            for h in hits[:5]
        ],
    }


def _score_labelled(case, result: dict) -> dict:
    paths = result["paths"]
    relevant = case.expected_path_substr
    return {
        "case_id": case.id,
        "question": case.question,
        "expected_path_substr": relevant,
        "hit@1": hit_at_k(paths, relevant, 1),
        "hit@3": hit_at_k(paths, relevant, 3),
        "hit@5": hit_at_k(paths, relevant, 5),
        "mrr": mrr(paths, relevant),
        "precision@3": precision_at_k(paths, relevant, 3),
        "passed_hit@3": hit_at_k(paths, relevant, 3) >= 1.0,
        "latency_ms": result["latency_ms"],
        "strategy": result["strategy"],
        "timings_ms": result["timings_ms"],
        "top_paths": paths[:5],
        "top_preview": result["top_preview"],
    }


def _aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {}
    keys = ["hit@1", "hit@3", "hit@5", "mrr", "precision@3", "latency_ms"]
    out: dict = {"n": len(rows)}
    for k in keys:
        vals = [float(r[k]) for r in rows if r.get(k) is not None]
        if not vals:
            continue
        out[k] = round(statistics.mean(vals), 4)
        if k == "latency_ms":
            out["latency_ms_p50"] = round(statistics.median(vals), 2)
            out["latency_ms_max"] = round(max(vals), 2)
    out["pass_rate_hit@3"] = round(
        sum(1 for r in rows if r.get("passed_hit@3")) / len(rows), 4
    )
    return out


def _citation_checks(hits: list[dict], expected_substr: list[str]) -> dict:
    """Citation accuracy against retrieved hits (no LLM answers)."""
    if not hits:
        return {
            "supported_relevant_cite": False,
            "rejected_fabricated_cite": False,
            "cross_chunk_support": False,
            "notes": "no_hits",
        }

    # Prefer a hit whose path matches the labelled substr.
    target = None
    for h in hits:
        path = str(h.get("relative_path") or "").lower()
        if any(s.lower() in path for s in expected_substr):
            target = h
            break
    if target is None:
        target = hits[0]

    path = str(target.get("relative_path") or "").replace("\\", "/")
    page = int(target.get("page_number") or 1)
    base = path.rsplit("/", 1)[-1]
    text = str(target.get("text") or "")
    # Use a content token from the chunk as the claim body.
    # Prefer distinctive tokens present in the chunk (HANS/GSTIN/etc.).
    # Keep the claim short (<=3 content tokens) so claim_supports_hit
    # only needs one overlap — mirrors real short firm bullets.
    candidates = re.findall(r"[A-Za-z]{4,}|\d{6,}", text)
    claim_token = "invoice"
    for cand in candidates:
        if cand.lower() in {"preview", "saved", "existing", "untouched", "terms"}:
            continue
        if cand.lower() in text.lower():
            claim_token = cand
            break
    # Must match citations._CITATION_RE: (path.pdf, pN)
    good_line = f"- {claim_token} seller ({base}, p{page})"
    bad_line = "- Invented fact about AcmeCorp (nonexistent_doc.pdf, p99)"

    cleaned_good, warn_good, supported = validate_claim_citations(
        good_line, hits, enabled=True, require_claim_relevance=True
    )
    cleaned_bad, warn_bad, supported_bad = validate_claim_citations(
        bad_line, hits, enabled=True, require_claim_relevance=True
    )
    # Cross-chunk: same path/page support via any matching hit text.
    same_page = [
        h
        for h in hits
        if str(h.get("relative_path") or "").replace("\\", "/").lower().endswith(
            base.lower()
        )
        and int(h.get("page_number") or -1) == page
    ]
    cross = False
    if same_page:
        cross = any(
            claim_supports_hit(claim_token, str(h.get("text") or ""))
            for h in same_page
        )

    return {
        "cited_path": path,
        "cited_page": page,
        "supported_relevant_cite": bool(supported and cleaned_good.strip()),
        "rejected_fabricated_cite": (not supported_bad)
        and any("bad_citation" in w or "dropped" in w for w in warn_bad),
        "cross_chunk_support": cross,
        "warn_good": warn_good[:5],
        "warn_bad": warn_bad[:5],
        "path_matches_label": any(
            s.lower() in path.lower() for s in expected_substr
        ),
    }


def _run_pipeline(name: str, *, rrf: bool, rewrite: bool, cases, obs_questions) -> dict:
    settings.HYBRID_RRF_ENABLED = rrf
    settings.QUERY_REWRITE_ENABLED = rewrite
    # Keep FTS on for both — baseline is dense + FTS merge.
    settings.HYBRID_FTS_ENABLED = True

    labelled_rows = []
    citation_rows = []
    for case in cases:
        if not case.labelled_retrieval or not case.expected_path_substr:
            continue
        result = _run_search(case.question, limit=5)
        row = _score_labelled(case, result)
        cite = _citation_checks(result["hits"], case.expected_path_substr)
        row["citation"] = cite
        labelled_rows.append(row)
        citation_rows.append(cite)

    observability = []
    for q in obs_questions:
        result = _run_search(q, limit=5)
        observability.append(
            {
                "question": q,
                "latency_ms": result["latency_ms"],
                "strategy": result["strategy"],
                "top_paths": result["paths"][:3],
                "fallback": result["fallback"],
                "timings_ms": result["timings_ms"],
            }
        )

    cite_n = len(citation_rows) or 1
    cite_metrics = {
        "n": len(citation_rows),
        "supported_relevant_cite_rate": round(
            sum(1 for c in citation_rows if c.get("supported_relevant_cite"))
            / cite_n,
            4,
        ),
        "rejected_fabricated_cite_rate": round(
            sum(1 for c in citation_rows if c.get("rejected_fabricated_cite"))
            / cite_n,
            4,
        ),
        "cross_chunk_support_rate": round(
            sum(1 for c in citation_rows if c.get("cross_chunk_support")) / cite_n,
            4,
        ),
        "path_matches_label_rate": round(
            sum(1 for c in citation_rows if c.get("path_matches_label")) / cite_n,
            4,
        ),
    }

    return {
        "pipeline": name,
        "config": {
            "HYBRID_FTS_ENABLED": True,
            "HYBRID_RRF_ENABLED": rrf,
            "QUERY_REWRITE_ENABLED": rewrite,
            "QDRANT_COLLECTION": settings.QDRANT_COLLECTION,
            "QDRANT_URL": settings.QDRANT_URL,
        },
        "labelled_aggregate": _aggregate(labelled_rows),
        "labelled_cases": labelled_rows,
        "citation_metrics": cite_metrics,
        "observability_queries": observability,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="/tmp/d61_live_bench")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # Connectivity probe (read-only).
    from qdrant_client import QdrantClient

    client = QdrantClient(url=settings.QDRANT_URL)
    col = settings.QDRANT_COLLECTION
    info = client.get_collection(col)
    connectivity = {
        "qdrant_url": settings.QDRANT_URL,
        "collection": col,
        "points_count": info.points_count,
        "status": str(info.status),
        "openai_key_set": bool(settings.OPENAI_API_KEY),
        "database_host": (settings.DATABASE_URL or "").split("@")[-1],
        "diagnosis_host_refusal": (
            "Host localhost:6333 refused because Compose does not publish "
            "qdrant ports; in-network http://qdrant:6333 works from api/worker."
        ),
    }

    cases = load_dataset("retrieval_cases")
    # Restore flags after runs.
    orig_rrf = settings.HYBRID_RRF_ENABLED
    orig_rw = settings.QUERY_REWRITE_ENABLED
    orig_fts = settings.HYBRID_FTS_ENABLED

    try:
        baseline = _run_pipeline(
            "baseline_dense_fts_merge",
            rrf=False,
            rewrite=False,
            cases=cases,
            obs_questions=CA_OBSERVABILITY_QUERIES,
        )
        d6 = _run_pipeline(
            "d6_rrf_query_rewrite",
            rrf=True,
            rewrite=True,
            cases=cases,
            obs_questions=CA_OBSERVABILITY_QUERIES,
        )
    finally:
        settings.HYBRID_RRF_ENABLED = orig_rrf
        settings.QUERY_REWRITE_ENABLED = orig_rw
        settings.HYBRID_FTS_ENABLED = orig_fts

    failures = []
    for pipe in (baseline, d6):
        for row in pipe["labelled_cases"]:
            if not row.get("passed_hit@3"):
                failures.append(
                    {
                        "pipeline": pipe["pipeline"],
                        "case_id": row["case_id"],
                        "question": row["question"],
                        "top_paths": row["top_paths"],
                        "hit@1": row["hit@1"],
                        "hit@3": row["hit@3"],
                        "mrr": row["mrr"],
                    }
                )

    report = {
        "run_id": f"d61_live_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scope": "D6.1 Controlled Live Retrieval Validation",
        "constraints": [
            "no_reindex",
            "no_reembed",
            "no_schema_change",
            "no_sparse_vectors",
            "no_gin_tsvector",
            "no_docker_architecture_change",
            "no_d7",
        ],
        "connectivity": connectivity,
        "label_note": (
            "Labelled set is D5 retrieval_cases path-substr labels "
            "(hans_sumitron) — weak graded relevance, not full qrels."
        ),
        "baseline": baseline,
        "d6_rrf": d6,
        "comparison": {
            "baseline_hit@1": baseline["labelled_aggregate"].get("hit@1"),
            "d6_hit@1": d6["labelled_aggregate"].get("hit@1"),
            "baseline_hit@3": baseline["labelled_aggregate"].get("hit@3"),
            "d6_hit@3": d6["labelled_aggregate"].get("hit@3"),
            "baseline_mrr": baseline["labelled_aggregate"].get("mrr"),
            "d6_mrr": d6["labelled_aggregate"].get("mrr"),
            "baseline_latency_ms": baseline["labelled_aggregate"].get("latency_ms"),
            "d6_latency_ms": d6["labelled_aggregate"].get("latency_ms"),
            "baseline_citation": baseline["citation_metrics"],
            "d6_citation": d6["citation_metrics"],
        },
        "retrieval_failures": failures,
    }

    (out / "d61_live_benchmark.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )

    # Compact markdown
    md = []
    md.append("# D6.1 Controlled Live Retrieval Validation\n")
    md.append(f"**Run:** `{report['run_id']}`  \n")
    md.append(f"**Collection:** `{col}` ({info.points_count} points)  \n")
    md.append(f"**Qdrant URL (in-network):** `{settings.QDRANT_URL}`\n")
    md.append("\n## Connectivity diagnosis\n")
    md.append(connectivity["diagnosis_host_refusal"] + "\n")
    md.append("\n## Labelled metrics (path-substr)\n")
    md.append("| Pipeline | Hit@1 | Hit@3 | Hit@5 | MRR | P@3 | Avg latency ms | Hit@3 pass |\n")
    md.append("|---|---:|---:|---:|---:|---:|---:|---:|\n")
    for pipe in (baseline, d6):
        a = pipe["labelled_aggregate"]
        md.append(
            f"| {pipe['pipeline']} | {a.get('hit@1')} | {a.get('hit@3')} | "
            f"{a.get('hit@5')} | {a.get('mrr')} | {a.get('precision@3')} | "
            f"{a.get('latency_ms')} | {a.get('pass_rate_hit@3')} |\n"
        )
    md.append("\n## Citation checks (synthetic claims on retrieved hits)\n")
    md.append("| Pipeline | Supported relevant | Reject fabricated | Cross-chunk |\n")
    md.append("|---|---:|---:|---:|\n")
    for pipe in (baseline, d6):
        c = pipe["citation_metrics"]
        md.append(
            f"| {pipe['pipeline']} | {c.get('supported_relevant_cite_rate')} | "
            f"{c.get('rejected_fabricated_cite_rate')} | "
            f"{c.get('cross_chunk_support_rate')} |\n"
        )
    md.append("\n## Failures (Hit@3 miss)\n")
    if not failures:
        md.append("None.\n")
    else:
        for f in failures:
            md.append(
                f"- **{f['pipeline']}** `{f['case_id']}`: hit@1={f['hit@1']} "
                f"hit@3={f['hit@3']} top={f['top_paths'][:3]}\n"
            )
    md.append("\n## Constraints honored\n")
    for c in report["constraints"]:
        md.append(f"- {c}\n")
    md.append("\n**D7 not started.**\n")
    (out / "D6_1_LIVE_RETRIEVAL_VALIDATION.md").write_text(
        "".join(md), encoding="utf-8"
    )

    print(json.dumps({"run_id": report["run_id"], "comparison": report["comparison"], "failures": len(failures), "out": str(out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
