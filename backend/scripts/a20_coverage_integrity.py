"""A20 read-only dataset coverage + Postgres/Qdrant integrity audit.

Writes:
  reports/A20_DATASET_COVERAGE.csv
  reports/A20_DOMAIN_COVERAGE.csv
  reports/A20_INTEGRITY_AUDIT.json

Rules: D:\\data read-only; no Qdrant/Postgres writes; never opens rag_docs.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.core.config import settings
from app.db import engine
from app.ingest.constants import (
    ALLOWED_EXTENSIONS,
    DENIED_EXTENSIONS,
    SKIPPED_DIRECTORIES,
)
from app.ingest.domain_guess import guess_domain
from app.ingest.qdrant_store import get_qdrant_client

REPORTS = Path(__file__).resolve().parents[2] / "reports"
COLLECTION = settings.QDRANT_COLLECTION


def _classify_fs(path: Path, data_root: Path) -> tuple[str, str]:
    """Return (policy_bucket, reason)."""
    rel = path.relative_to(data_root).as_posix()
    parts = Path(rel).parts
    for part in parts[:-1]:
        if part.lower() in SKIPPED_DIRECTORIES or part in SKIPPED_DIRECTORIES:
            return "skip_dir", f"skipped_directory:{part}"
    ext = path.suffix.lower()
    if ext in DENIED_EXTENSIONS:
        return "deny", f"denied_extension:{ext or '(none)'}"
    if ext in ALLOWED_EXTENSIONS:
        return "allow", "allowlisted"
    if not ext:
        return "unsupported", "no_extension"
    return "unsupported", f"unsupported_extension:{ext}"


def _map_coverage_class(
    *,
    policy: str,
    status: str | None,
    chunks: int,
    q_points: int,
    is_dup_of_embedded: bool,
) -> str:
    if policy == "deny":
        return "EXCLUDED_BY_POLICY"
    if policy == "skip_dir":
        return "EXCLUDED_BY_POLICY"
    if policy == "unsupported":
        return "UNSUPPORTED_FORMAT"
    if is_dup_of_embedded and status is None:
        return "DUPLICATE_CONTENT"
    if status is None:
        if policy == "allow":
            return "DUPLICATE_CONTENT" if is_dup_of_embedded else "REGISTERED_BUT_NOT_PROCESSED"
        return "UNSUPPORTED_FORMAT"
    if status == "embedded" and chunks > 0 and q_points > 0:
        return "FULLY_SEARCHABLE"
    if status == "embedded" and (chunks == 0 or q_points == 0):
        return "PROCESSING_ERROR"
    if status == "needs_ocr":
        return "NEEDS_OCR"
    if status == "discovered":
        return "UNSUPPORTED_FORMAT"  # registered non-PDF without parser
    if status in {"parsed", "chunked"}:
        return "PARSED_BUT_NOT_EMBEDDED"
    if status in {"parse_failed", "unreadable"}:
        return "UNREADABLE"
    return "REGISTERED_BUT_NOT_PROCESSED"


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    data_root = Path(settings.DATA_ROOT)
    assert COLLECTION != "rag_docs"

    # --- Postgres registry ---
    with engine.connect() as conn:
        docs = [
            dict(r)
            for r in conn.execute(
                text(
                    """
                    SELECT id, relative_path, extension, size_bytes, content_hash,
                           hash_skipped_reason, ingest_status
                    FROM documents
                    """
                )
            ).mappings()
        ]
        page_counts = dict(
            conn.execute(
                text(
                    "SELECT document_id, COUNT(*) FROM document_pages GROUP BY document_id"
                )
            ).all()
        )
        chunk_counts = dict(
            conn.execute(
                text(
                    "SELECT document_id, COUNT(*) FROM document_chunks GROUP BY document_id"
                )
            ).all()
        )
        total_pages = conn.execute(text("SELECT COUNT(*) FROM document_pages")).scalar()
        total_chunks = conn.execute(
            text("SELECT COUNT(*) FROM document_chunks")
        ).scalar()
        chunk_ids = [
            int(r[0])
            for r in conn.execute(text("SELECT id FROM document_chunks")).all()
        ]
        status_counts = dict(
            conn.execute(
                text(
                    "SELECT ingest_status, COUNT(*) FROM documents GROUP BY ingest_status"
                )
            ).all()
        )

    by_path = {d["relative_path"].replace("\\", "/"): d for d in docs}
    hash_to_docs: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        if d.get("content_hash"):
            hash_to_docs[d["content_hash"]].append(d)

    # Prefer A14 hash-proven unregistered duplicates when available.
    a14_path = REPORTS / "A14_unregistered_files.csv"
    a14_dup_paths: set[str] = set()
    a14_meta: dict[str, dict] = {}
    if a14_path.is_file():
        with a14_path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                rel_a = (row.get("relative_path") or "").replace("\\", "/")
                a14_meta[rel_a] = row
                reason = (row.get("primary_reason") or "").lower()
                if "duplicate" in reason:
                    a14_dup_paths.add(rel_a)

    # --- Qdrant scroll (read-only) ---
    client = get_qdrant_client()
    info = client.get_collection(COLLECTION)
    vectors_cfg = info.config.params.vectors
    q_doc_counts: Counter[int] = Counter()
    q_ids: set[int] = set()
    payload_missing = Counter()
    payload_chunk_mismatch = 0
    sample_dims: list[int] = []
    offset = None
    scanned = 0
    while True:
        points, offset = client.scroll(
            collection_name=COLLECTION,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=scanned < 3,
        )
        if not points:
            break
        for p in points:
            scanned += 1
            pid = int(p.id) if not isinstance(p.id, str) else p.id
            if isinstance(pid, int):
                q_ids.add(pid)
            payload = p.payload or {}
            for key in (
                "document_id",
                "chunk_id",
                "page_number",
                "chunk_index",
                "relative_path",
                "text",
            ):
                if key not in payload or payload.get(key) is None:
                    payload_missing[key] += 1
            doc_id = payload.get("document_id")
            if doc_id is not None:
                q_doc_counts[int(doc_id)] += 1
            chunk_id = payload.get("chunk_id")
            if (
                isinstance(pid, int)
                and chunk_id is not None
                and int(chunk_id) != pid
            ):
                payload_chunk_mismatch += 1
            if getattr(p, "vector", None) is not None and isinstance(p.vector, list):
                sample_dims.append(len(p.vector))
        if offset is None:
            break

    pg_chunk_set = set(chunk_ids)
    missing_ids = sorted(pg_chunk_set - q_ids)
    orphan_ids = sorted(q_ids - pg_chunk_set)

    embedded_zero_q = []
    for d in docs:
        if d["ingest_status"] != "embedded":
            continue
        did = int(d["id"])
        if q_doc_counts.get(did, 0) == 0:
            embedded_zero_q.append(did)

    # --- Filesystem walk ---
    rows_out: list[dict] = []
    fs_policy = Counter()
    for path in data_root.rglob("*"):
        if not path.is_file():
            continue
        try:
            rel = path.relative_to(data_root).as_posix()
        except ValueError:
            continue
        policy, reason = _classify_fs(path, data_root)
        fs_policy[policy] += 1
        size = path.stat().st_size
        ext = path.suffix.lower() or "(none)"
        domain = guess_domain(rel)
        reg = by_path.get(rel)
        doc_id = int(reg["id"]) if reg else None
        status = reg["ingest_status"] if reg else None
        content_hash = reg.get("content_hash") if reg else None
        pages = int(page_counts.get(doc_id, 0)) if doc_id else 0
        chunks = int(chunk_counts.get(doc_id, 0)) if doc_id else 0
        q_points = int(q_doc_counts.get(doc_id, 0)) if doc_id else 0

        a14 = a14_meta.get(rel)
        is_dup = rel in a14_dup_paths

        coverage = _map_coverage_class(
            policy=policy,
            status=status,
            chunks=chunks,
            q_points=q_points,
            is_dup_of_embedded=is_dup,
        )
        if reg is None and policy == "allow" and not is_dup:
            if ext == ".json":
                coverage = "UNSUPPORTED_FORMAT"  # schemas deferred from MVP
            elif a14 and "duplicate" in (a14.get("primary_reason") or "").lower():
                coverage = "DUPLICATE_CONTENT"
            else:
                coverage = "REGISTERED_BUT_NOT_PROCESSED"

        searchable = coverage == "FULLY_SEARCHABLE"
        rows_out.append(
            {
                "relative_path": rel,
                "extension": ext,
                "size_bytes": size,
                "content_hash": content_hash or "",
                "domain": domain,
                "policy_bucket": policy,
                "policy_reason": reason,
                "document_id": doc_id or "",
                "ingest_status": status or "",
                "page_count": pages,
                "chunk_count": chunks,
                "qdrant_point_count": q_points,
                "searchable": searchable,
                "coverage_class": coverage,
                "exclusion_or_failure_reason": ""
                if searchable
                else (
                    reason
                    if policy != "allow"
                    else (
                        status
                        or (
                            (a14.get("primary_reason") if a14 else None)
                            or ("duplicate_content" if is_dup else "unregistered_allowlisted")
                        )
                    )
                ),
            }
        )

    # Ensure every registered doc appears even if path missing on disk
    seen = {r["relative_path"] for r in rows_out}
    for d in docs:
        rel = d["relative_path"].replace("\\", "/")
        if rel in seen:
            continue
        did = int(d["id"])
        chunks = int(chunk_counts.get(did, 0))
        q_points = int(q_doc_counts.get(did, 0))
        coverage = _map_coverage_class(
            policy="allow",
            status=d["ingest_status"],
            chunks=chunks,
            q_points=q_points,
            is_dup_of_embedded=False,
        )
        rows_out.append(
            {
                "relative_path": rel,
                "extension": d.get("extension") or "",
                "size_bytes": d.get("size_bytes") or 0,
                "content_hash": d.get("content_hash") or "",
                "domain": guess_domain(rel),
                "policy_bucket": "allow",
                "policy_reason": "registered_missing_on_disk",
                "document_id": did,
                "ingest_status": d["ingest_status"],
                "page_count": int(page_counts.get(did, 0)),
                "chunk_count": chunks,
                "qdrant_point_count": q_points,
                "searchable": coverage == "FULLY_SEARCHABLE",
                "coverage_class": coverage,
                "exclusion_or_failure_reason": "path_missing_on_disk",
            }
        )

    rows_out.sort(key=lambda r: r["relative_path"])

    cov_path = REPORTS / "A20_DATASET_COVERAGE.csv"
    with cov_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        writer.writeheader()
        writer.writerows(rows_out)

    class_counts = Counter(r["coverage_class"] for r in rows_out)
    searchable_rows = [r for r in rows_out if r["searchable"]]

    # --- Domain coverage (searchable only) ---
    domain_map = {
        "accounting_finance": {
            "path_any": ("bank", "finance", "ratio", "ind_as", "ifrs", "cost"),
            "domains": {"firm", "rbi_banking", "audit"},
        },
        "taxation": {
            "path_any": ("itr", "gst", "tax", "tds", "tcs", "cbdt"),
            "domains": {"direct_tax", "audit"},
        },
        "company_law": {
            "path_any": ("company_law", "mca", "roc", "companies"),
            "domains": {"company_law", "firm"},
        },
        "audit": {
            "path_any": ("audit", "engagement", "lfar", "guidance note"),
            "domains": {"audit", "firm"},
        },
        "regulatory_other": {
            "path_any": ("rbi", "sebi", "municipal", "mohua", "labour"),
            "domains": {"rbi_banking", "municipal"},
        },
        "firm_specific": {
            "path_any": ("sample_", "hans", "sumitron", "invoice"),
            "domains": {"firm", "unknown"},
        },
    }

    domain_rows = []
    for name, spec in domain_map.items():
        matched = []
        for r in searchable_rows:
            path_l = r["relative_path"].lower()
            if r["domain"] in spec["domains"] or any(
                tok in path_l for tok in spec["path_any"]
            ):
                matched.append(r)
        # de-dupe by path
        uniq = {m["relative_path"]: m for m in matched}
        matched = list(uniq.values())
        domain_rows.append(
            {
                "domain": name,
                "searchable_documents": len(matched),
                "searchable_chunks": sum(int(m["chunk_count"]) for m in matched),
                "example_paths": " | ".join(
                    m["relative_path"] for m in matched[:5]
                ),
                "notes": (
                    "Path/domain heuristic over searchable embedded PDFs only; "
                    "folder name alone is not treated as proof of topical depth."
                ),
            }
        )

    dom_path = REPORTS / "A20_DOMAIN_COVERAGE.csv"
    with dom_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(domain_rows[0].keys()))
        writer.writeheader()
        writer.writerows(domain_rows)

    integrity = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_root": str(data_root),
        "collection": COLLECTION,
        "fs_total_files": sum(fs_policy.values()),
        "fs_policy_counts": dict(fs_policy),
        "coverage_class_counts": dict(class_counts),
        "coverage_rows": len(rows_out),
        "postgres": {
            "documents": len(docs),
            "status_counts": status_counts,
            "pages": int(total_pages),
            "chunks": int(total_chunks),
        },
        "qdrant": {
            "points_count": info.points_count,
            "scrolled": scanned,
            "unique_point_ids": len(q_ids),
            "vector_size": getattr(vectors_cfg, "size", None),
            "distance": str(getattr(vectors_cfg, "distance", None)),
            "sample_vector_dims": sample_dims,
            "embedding_model_setting": settings.EMBEDDING_MODEL,
            "embedding_dims_setting": settings.EMBEDDING_DIMS,
        },
        "consistency": {
            "chunk_point_count_equal": int(total_chunks) == int(info.points_count),
            "missing_pg_chunk_ids_in_qdrant": len(missing_ids),
            "orphan_qdrant_point_ids": len(orphan_ids),
            "duplicate_point_ids": scanned - len(q_ids),
            "payload_chunk_id_mismatch": payload_chunk_mismatch,
            "payload_missing_keys": dict(payload_missing),
            "embedded_docs_with_zero_qdrant_points": embedded_zero_q,
            "missing_id_sample": missing_ids[:20],
            "orphan_id_sample": orphan_ids[:20],
        },
        "searchable_documents": len(searchable_rows),
        "searchable_chunks": sum(int(r["chunk_count"]) for r in searchable_rows),
        "rules": {
            "data_root_read_only": True,
            "no_qdrant_writes": True,
            "no_postgres_writes": True,
            "legacy_rag_docs_untouched": True,
        },
    }

    int_path = REPORTS / "A20_INTEGRITY_AUDIT.json"
    int_path.write_text(json.dumps(integrity, indent=2), encoding="utf-8")

    print(json.dumps(
        {
            "coverage_csv": str(cov_path),
            "domain_csv": str(dom_path),
            "integrity_json": str(int_path),
            "fs_total": integrity["fs_total_files"],
            "coverage_classes": dict(class_counts),
            "searchable_documents": integrity["searchable_documents"],
            "chunks": int(total_chunks),
            "qdrant_points": info.points_count,
            "missing": len(missing_ids),
            "orphans": len(orphan_ids),
        },
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
