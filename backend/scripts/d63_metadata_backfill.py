"""D6.3 controlled doc_type backfill with content-based evidence.

Does NOT classify Audit_Tax as statute merely from path.
Exports before/after CSV and applies updates in one transaction.
Also patches Qdrant payloads for affected document_ids.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from qdrant_client.http import models as qmodels
from sqlalchemy import text

from app.core.config import settings
from app.db import SessionLocal
from app.ingest.qdrant_store import get_qdrant_client

OUT = Path("/tmp/d63_meta") if Path("/tmp").exists() else Path("evaluation_results/d63_retrieval_bench")
# Prefer host-mounted path when running outside container via copy of results
HOST_OUT_HINT = Path(r"D:\workspace\INVOICE_RAG\reports\d63_backups")


def _classify_from_evidence(path: str, sample_text: str) -> tuple[str | None, str]:
    """Return (new_doc_type or None, reason). None means leave unchanged."""
    p = path.replace("\\", "/").lower()
    t = (sample_text or "").lower()

    # New statutory_gst files — already set correctly.
    if p.startswith("statutory_gst/cgst_act"):
        return "statute", "verified_cgst_act_ingest"
    if p.startswith("statutory_gst/cgst_rules"):
        return "rules", "verified_cgst_rules_ingest"

    # Explicit samples / guidance
    if p.startswith("sample_") or "/sample" in p:
        return "sample", "path_sample_prefix"
    if "guidance note" in p or "guidance_note" in p:
        return "guidance_note", "path_guidance_note"

    # Audit_Tax: content-based only
    if "audit_tax/" in p or p.startswith("audit_tax/"):
        # Tax-audit / Form 3CD practice materials — NOT primary legislation.
        if any(
            k in t
            for k in (
                "form no. 3cd",
                "form 3cd",
                "tax audit",
                "clause 44",
                "clause 21",
                "44ab",
            )
        ):
            return None, "audit_tax_practice_material_keep_other"
        if "cgst act" in t and ("section 16" in t or "section 17" in t):
            # Secondary commentary citing CGST — still not the Act itself.
            return None, "audit_tax_cites_cgst_keep_other"
        return None, "audit_tax_insufficient_evidence_keep_other"

    return None, "no_change_rule"


def main() -> None:
    out_dir = HOST_OUT_HINT if HOST_OUT_HINT.exists() else OUT
    out_dir.mkdir(parents=True, exist_ok=True)

    session = SessionLocal()
    report = {"updates": [], "skipped": [], "qdrant_payload_updates": []}
    try:
        rows = session.execute(
            text(
                """
                SELECT d.id, d.relative_path, d.doc_type, d.ingest_status,
                       left(coalesce((
                         SELECT string_agg(c.text, ' ')
                         FROM (
                           SELECT text FROM document_chunks
                           WHERE document_id = d.id
                           ORDER BY page_number, chunk_index
                           LIMIT 8
                         ) c
                       ), ''), 4000) AS sample_text
                FROM documents d
                WHERE d.ingest_status = 'embedded'
                  AND (
                    d.relative_path ILIKE 'Audit_Tax/%'
                    OR d.relative_path ILIKE 'statutory_gst/%'
                    OR d.relative_path ILIKE 'sample_%'
                    OR d.relative_path ILIKE '%Guidance Note%'
                  )
                ORDER BY d.id
                """
            )
        ).mappings().all()

        before_path = out_dir / "metadata_before_candidates.csv"
        with before_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(
                fh,
                fieldnames=["id", "relative_path", "doc_type", "proposed", "reason"],
            )
            w.writeheader()
            proposed_updates = []
            for r in rows:
                new_type, reason = _classify_from_evidence(
                    r["relative_path"], r["sample_text"] or ""
                )
                w.writerow(
                    {
                        "id": r["id"],
                        "relative_path": r["relative_path"],
                        "doc_type": r["doc_type"],
                        "proposed": new_type or "",
                        "reason": reason,
                    }
                )
                if new_type and new_type != (r["doc_type"] or ""):
                    proposed_updates.append((r["id"], r["relative_path"], r["doc_type"], new_type, reason))
                else:
                    report["skipped"].append(
                        {
                            "id": r["id"],
                            "relative_path": r["relative_path"],
                            "doc_type": r["doc_type"],
                            "reason": reason,
                        }
                    )

        # Apply updates
        for doc_id, rel, old, new, reason in proposed_updates:
            session.execute(
                text("UPDATE documents SET doc_type = :n WHERE id = :i"),
                {"n": new, "i": doc_id},
            )
            report["updates"].append(
                {
                    "id": doc_id,
                    "relative_path": rel,
                    "old": old,
                    "new": new,
                    "reason": reason,
                }
            )
        session.commit()

        # Qdrant payload patch for updated docs (+ ensure statutory_gst payloads)
        client = get_qdrant_client()
        touch_ids = [u["id"] for u in report["updates"]]
        # Also refresh payload doc_type for newly ingested statutory docs even if unchanged
        for r in rows:
            if str(r["relative_path"]).startswith("statutory_gst/"):
                if r["id"] not in touch_ids:
                    touch_ids.append(r["id"])
        for doc_id in touch_ids:
            row = session.execute(
                text("SELECT doc_type FROM documents WHERE id = :i"),
                {"i": doc_id},
            ).mappings().first()
            if not row:
                continue
            client.set_payload(
                collection_name=settings.QDRANT_COLLECTION,
                payload={"doc_type": row["doc_type"]},
                points=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="document_id",
                            match=qmodels.MatchValue(value=int(doc_id)),
                        )
                    ]
                ),
            )
            report["qdrant_payload_updates"].append(
                {"document_id": doc_id, "doc_type": row["doc_type"]}
            )

        after_path = out_dir / "metadata_after_candidates.csv"
        after_rows = session.execute(
            text(
                """
                SELECT id, relative_path, doc_type FROM documents
                WHERE id = ANY(:ids) OR relative_path ILIKE 'Audit_Tax/%'
                   OR relative_path ILIKE 'statutory_gst/%'
                ORDER BY id
                """
            ),
            {"ids": touch_ids or [0]},
        ).mappings().all()
        with after_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["id", "relative_path", "doc_type"])
            w.writeheader()
            for r in after_rows:
                w.writerow(dict(r))

        # Rollback helper SQL
        rollback = out_dir / "metadata_rollback.sql"
        lines = ["BEGIN;"]
        for u in report["updates"]:
            if u["old"] is None:
                old_sql = "NULL"
            else:
                old_sql = "'" + str(u["old"]).replace("'", "''") + "'"
            lines.append(
                f"UPDATE documents SET doc_type = {old_sql} WHERE id = {u['id']};"
            )
        lines.append("COMMIT;")
        rollback.write_text("\n".join(lines) + "\n", encoding="utf-8")

        (out_dir / "metadata_backfill_report.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        print(json.dumps({"ok": True, "updates": len(report["updates"]), "skipped": len(report["skipped"]), "qdrant": len(report["qdrant_payload_updates"])}, indent=2))
    except Exception as exc:
        session.rollback()
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
