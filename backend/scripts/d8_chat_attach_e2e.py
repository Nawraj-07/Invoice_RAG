"""D8 E2E: upload PDF → Ready → /chat with document_ids + mode=ask."""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

KEY_PATH = Path("/tmp/ui_test_api_key.txt")
BASE = "http://127.0.0.1:8000"
OUT = Path("/tmp/d8_e2e_results.json")


def ensure_key() -> str:
    if KEY_PATH.exists() and KEY_PATH.read_text().strip():
        return KEY_PATH.read_text().strip()
    from app.db import SessionLocal
    from app.document_intelligence.auth import generate_api_key, hash_api_key
    from app.models.user import ApiKey, User

    s = SessionLocal()
    raw = generate_api_key()
    u = User(display_name="d8_e2e_user")
    s.add(u)
    s.flush()
    s.add(
        ApiKey(
            user_id=u.id,
            label="d8-e2e",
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
        with urllib.request.urlopen(request, timeout=120) as resp:
            return resp.status, resp.read().decode()
    except Exception as exc:  # noqa: BLE001
        if hasattr(exc, "read"):
            return getattr(exc, "code", 0), exc.read().decode()
        raise


def multipart(files_fields, form_fields):
    boundary = "----d8boundary"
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
    """Minimal text PDF (no reportlab dependency)."""
    lines = [
        "BT /F1 12 Tf 72 720 Td (CA Agent D8 Test Invoice) Tj ET",
        "BT /F1 12 Tf 72 700 Td (Vendor: Sumitron Contoso Private Limited) Tj ET",
        "BT /F1 12 Tf 72 680 Td (Invoice Number: INV-D8-998877) Tj ET",
        "BT /F1 12 Tf 72 660 Td (Total Amount Payable: INR 42750.00) Tj ET",
        "BT /F1 12 Tf 72 640 Td (GSTIN: 29AABCU9603R1ZM) Tj ET",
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
    results: dict = {"steps": []}
    key = ensure_key()
    auth = {"Authorization": f"Bearer {key}"}

    st, body = req(
        "POST",
        "/conversations",
        data=json.dumps({"title": "D8 attach chat"}).encode(),
        headers={**auth, "Content-Type": "application/json"},
    )
    results["steps"].append({"conv": st})
    conv = json.loads(body)["id"]

    pdf = make_pdf()
    payload, mh = multipart(
        [("files", "d8_sample_invoice.pdf", pdf, "application/pdf")],
        {"scope": "chat", "conversation_id": conv},
    )
    st, body = req("POST", "/documents/upload", data=payload, headers={**auth, **mh})
    results["steps"].append({"upload": st, "body": body[:300]})
    doc = json.loads(body)["documents"][0]
    doc_id = doc["id"]

    status = doc.get("status")
    for _ in range(45):
        st, body = req("GET", f"/documents/{doc_id}/status", headers=auth)
        status = json.loads(body).get("status")
        if status in {"ready", "failed"}:
            break
        time.sleep(2)
    results["steps"].append({"final_status": status, "document_id": doc_id})

    chat_body = {
        "question": "What is the invoice number and total amount on this document?",
        "dry_run": False,
        "history": [],
        "conversation_id": conv,
        "document_ids": [doc_id],
        "mode": "ask",
        "limit": 3,
    }
    st, body = req(
        "POST",
        "/chat",
        data=json.dumps(chat_body).encode(),
        headers={**auth, "Content-Type": "application/json"},
    )
    chat = json.loads(body) if st == 200 else {"raw": body}
    answer = (chat.get("answer") or "") if isinstance(chat, dict) else ""
    results["chat"] = {
        "status": st,
        "answer_source": chat.get("answer_source") if isinstance(chat, dict) else None,
        "route": chat.get("route") if isinstance(chat, dict) else None,
        "answer_preview": answer[:500],
        "mentions_invoice": "INV-D8-998877" in answer or "998877" in answer,
        "mentions_amount": "42,750" in answer or "42750" in answer.replace(",", ""),
        "hits": len(chat.get("hits") or []) if isinstance(chat, dict) else 0,
    }

    # firm RAG smoke without document_ids
    st2, body2 = req(
        "POST",
        "/chat",
        data=json.dumps(
            {
                "question": "What is working capital in one short sentence?",
                "dry_run": False,
                "history": [],
                "limit": 3,
            }
        ).encode(),
        headers={**auth, "Content-Type": "application/json"},
    )
    firm = json.loads(body2) if st2 == 200 else {}
    results["firm_chat"] = {
        "status": st2,
        "answer_source": firm.get("answer_source"),
        "route": firm.get("route"),
        "answer_preview": (firm.get("answer") or "")[:240],
    }

    # Qdrant firm count
    from qdrant_client import QdrantClient
    from app.core.config import settings

    client = QdrantClient(url=settings.QDRANT_URL)
    firm_col = client.get_collection(settings.QDRANT_COLLECTION)
    upload_col = client.get_collection(settings.QDRANT_UPLOAD_COLLECTION)
    results["qdrant"] = {
        "firm_collection": settings.QDRANT_COLLECTION,
        "firm_points": firm_col.points_count,
        "upload_collection": settings.QDRANT_UPLOAD_COLLECTION,
        "upload_points": upload_col.points_count,
    }

    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2)[:2500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
