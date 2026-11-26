"""Phase 1 chatbot readiness: firm RAG + D8 upload Q&A + negative checks."""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

from app.core.config import settings
from app.document_intelligence.validation import validate_upload
from app.db import SessionLocal
from app.document_intelligence.auth import generate_api_key, hash_api_key
from app.models.user import ApiKey, User
from qdrant_client import QdrantClient

BASE = "http://127.0.0.1:8000"
OUT = Path("/tmp/phase1_chatbot_readiness.json")
KEY_PATH = Path("/tmp/phase1_api_key.txt")


def ensure_key() -> str:
    if KEY_PATH.exists() and KEY_PATH.read_text().strip():
        return KEY_PATH.read_text().strip()
    s = SessionLocal()
    raw = generate_api_key()
    u = User(display_name="phase1_readiness")
    s.add(u)
    s.flush()
    s.add(
        ApiKey(
            user_id=u.id,
            label="phase1",
            key_prefix=raw[:12],
            key_hash=hash_api_key(raw),
        )
    )
    s.commit()
    s.close()
    KEY_PATH.write_text(raw)
    return raw


def req(method: str, path: str, data: bytes | None = None, headers=None):
    h = dict(headers or {})
    request = urllib.request.Request(BASE + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(request, timeout=180) as resp:
            return resp.status, resp.read().decode()
    except Exception as exc:  # noqa: BLE001
        if hasattr(exc, "read"):
            return getattr(exc, "code", 0), exc.read().decode()
        raise


def multipart(files_fields, form_fields):
    boundary = "----phase1boundary"
    parts: list[bytes] = []
    for name, val in form_fields.items():
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{val}\r\n"
            ).encode()
        )
    for field, filename, content, ctype in files_fields:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{field}"; '
                f'filename="{filename}"\r\n'
                f"Content-Type: {ctype}\r\n\r\n"
            ).encode()
            + content
            + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), {
        "Content-Type": f"multipart/form-data; boundary={boundary}"
    }


def make_pdf() -> bytes:
    lines = [
        "BT /F1 12 Tf 72 720 Td (Phase1 Readiness Invoice) Tj ET",
        "BT /F1 12 Tf 72 700 Td (Vendor: Contoso Traders India) Tj ET",
        "BT /F1 12 Tf 72 680 Td (Invoice Number: INV-P1-445566) Tj ET",
        "BT /F1 12 Tf 72 660 Td (Total Amount Payable: INR 91800.00) Tj ET",
        "BT /F1 12 Tf 72 640 Td (GSTIN: 27AABCU9603R1ZM) Tj ET",
    ]
    stream = "\n".join(lines).encode("latin-1", errors="ignore")
    objs = []
    objs.append(b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n")
    objs.append(b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n")
    objs.append(
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>endobj\n"
    )
    objs.append(
        f"4 0 obj<< /Length {len(stream)} >>stream\n".encode()
        + stream
        + b"\nendstream\nendobj\n"
    )
    objs.append(
        b"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n"
    )
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        f"trailer<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(out)


def main() -> int:
    results: dict = {"ok": True, "tests": []}
    key = ensure_key()
    auth = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    def add(name: str, passed: bool, detail: dict | None = None):
        results["tests"].append({"name": name, "pass": passed, "detail": detail or {}})
        if not passed:
            results["ok"] = False

    # Health
    st, body = req("GET", "/health")
    health = json.loads(body) if st == 200 else {}
    add("api_health", st == 200 and health.get("status") == "ok", health)

    # Firm RAG without document_ids
    st, body = req(
        "POST",
        "/chat",
        data=json.dumps(
            {
                "question": "Explain working capital in one short sentence.",
                "dry_run": False,
                "history": [],
                "limit": 3,
            }
        ).encode(),
        headers=auth,
    )
    firm = json.loads(body) if st == 200 else {"raw": body}
    firm_ans = (firm.get("answer") or "") if isinstance(firm, dict) else ""
    add(
        "firm_rag_chat",
        st == 200 and len(firm_ans) > 20,
        {
            "status": st,
            "route": firm.get("route") if isinstance(firm, dict) else None,
            "answer_source": firm.get("answer_source") if isinstance(firm, dict) else None,
            "preview": firm_ans[:240],
            "hits": len(firm.get("hits") or []) if isinstance(firm, dict) else 0,
        },
    )

    # Follow-up with history
    st, body = req(
        "POST",
        "/chat",
        data=json.dumps(
            {
                "question": "Give one example using numbers.",
                "dry_run": False,
                "history": [
                    {"role": "user", "content": "Explain working capital in one short sentence."},
                    {"role": "assistant", "content": firm_ans[:500]},
                ],
                "limit": 3,
            }
        ).encode(),
        headers=auth,
    )
    follow = json.loads(body) if st == 200 else {}
    add(
        "firm_rag_followup",
        st == 200 and bool(follow.get("answer")),
        {"status": st, "preview": (follow.get("answer") or "")[:200]},
    )

    # Preview dry_run
    st, body = req(
        "POST",
        "/chat",
        data=json.dumps(
            {
                "question": "What is GST input tax credit?",
                "dry_run": True,
                "history": [],
                "limit": 3,
            }
        ).encode(),
        headers=auth,
    )
    preview = json.loads(body) if st == 200 else {}
    add(
        "preview_dry_run",
        st == 200 and (preview.get("mode") == "dry_run" or bool(preview.get("hits") is not None)),
        {"status": st, "mode": preview.get("mode"), "hits": len(preview.get("hits") or [])},
    )

    # Invalid file rejection
    vr = validate_upload(filename="malware.exe", data=b"MZ" + b"\x00" * 32)
    add("reject_exe", vr.ok is False, {"error": vr.error})

    # D8 upload + Ready + ask
    st, body = req(
        "POST",
        "/conversations",
        data=json.dumps({"title": "Phase1 readiness"}).encode(),
        headers=auth,
    )
    conv = json.loads(body)["id"] if st == 200 else None
    add("create_conversation", st == 200 and bool(conv), {"status": st})

    pdf = make_pdf()
    payload, mh = multipart(
        [("files", "phase1_invoice.pdf", pdf, "application/pdf")],
        {"scope": "chat", "conversation_id": conv},
    )
    auth_upload = {"Authorization": f"Bearer {key}"}
    st, body = req("POST", "/documents/upload", data=payload, headers={**auth_upload, **mh})
    docs = json.loads(body).get("documents", []) if st == 200 else []
    doc_id = docs[0]["id"] if docs else None
    add("upload_pdf", st == 200 and doc_id is not None, {"status": st, "document_id": doc_id})

    status = None
    if doc_id:
        for _ in range(45):
            st, body = req("GET", f"/documents/{doc_id}/status", headers=auth_upload)
            status = json.loads(body).get("status") if st == 200 else None
            if status in {"ready", "failed"}:
                break
            time.sleep(2)
    add("upload_ready", status == "ready", {"status": status, "document_id": doc_id})

    st, body = req(
        "POST",
        "/chat",
        data=json.dumps(
            {
                "question": "What is the invoice number and total amount?",
                "dry_run": False,
                "history": [],
                "conversation_id": conv,
                "document_ids": [doc_id] if doc_id else [],
                "mode": "ask",
                "limit": 3,
            }
        ).encode(),
        headers=auth,
    )
    up = json.loads(body) if st == 200 else {}
    ans = up.get("answer") or ""
    grounded = ("INV-P1-445566" in ans) or ("445566" in ans) or ("91800" in ans.replace(",", ""))
    add(
        "upload_document_qa",
        st == 200 and up.get("answer_source") == "uploaded_documents" and grounded,
        {
            "status": st,
            "answer_source": up.get("answer_source"),
            "route": up.get("route"),
            "grounded": grounded,
            "preview": ans[:300],
        },
    )

    # Follow-up on same upload
    st, body = req(
        "POST",
        "/chat",
        data=json.dumps(
            {
                "question": "What is the vendor GSTIN?",
                "dry_run": False,
                "history": [
                    {"role": "user", "content": "What is the invoice number and total amount?"},
                    {"role": "assistant", "content": ans[:500]},
                ],
                "conversation_id": conv,
                "document_ids": [doc_id] if doc_id else [],
                "mode": "ask",
                "limit": 3,
            }
        ).encode(),
        headers=auth,
    )
    up2 = json.loads(body) if st == 200 else {}
    ans2 = up2.get("answer") or ""
    add(
        "upload_followup_qa",
        st == 200 and ("27AABCU9603R1ZM" in ans2 or "GSTIN" in ans2.upper()),
        {"status": st, "preview": ans2[:240], "answer_source": up2.get("answer_source")},
    )

    client = QdrantClient(url=settings.QDRANT_URL)
    firm = client.get_collection(settings.QDRANT_COLLECTION)
    uploads = client.get_collection(settings.QDRANT_UPLOAD_COLLECTION)
    add(
        "qdrant_isolation",
        firm.points_count == 141156,
        {
            "firm_points": firm.points_count,
            "upload_points": uploads.points_count,
            "firm_collection": settings.QDRANT_COLLECTION,
            "upload_collection": settings.QDRANT_UPLOAD_COLLECTION,
        },
    )

    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    return 0 if results["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
