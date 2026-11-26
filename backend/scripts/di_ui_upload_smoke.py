"""Document Intelligence upload smoke for UI acceptance (runs in api container)."""

from __future__ import annotations

import io
import json
import time
import urllib.request
import zipfile
from pathlib import Path

from app.document_intelligence.validation import validate_upload

KEY = Path("/tmp/ui_test_api_key.txt").read_text().strip()
BASE = "http://127.0.0.1:8000"
HEADERS = {"Authorization": f"Bearer {KEY}"}


def req(method: str, path: str, data: bytes | None = None, headers_extra=None):
    h = dict(HEADERS)
    if headers_extra:
        h.update(headers_extra)
    request = urllib.request.Request(BASE + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(request, timeout=90) as resp:
            return resp.status, resp.read().decode()
    except Exception as exc:  # noqa: BLE001
        if hasattr(exc, "read"):
            return getattr(exc, "code", 0), exc.read().decode()
        raise


def multipart(files_fields, form_fields):
    boundary = "----caagentboundary7"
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


def ooxml(main_name: str, main_xml: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>',
        )
        zf.writestr(main_name, main_xml)
    return buf.getvalue()


def main() -> int:
    st, body = req(
        "POST",
        "/conversations",
        data=json.dumps({"title": "UI test chat"}).encode(),
        headers_extra={"Content-Type": "application/json"},
    )
    print("conv", st, body[:200])
    conv = json.loads(body)["id"]

    results: dict = {}
    exe = b"MZ" + b"\x00" * 20
    vr = validate_upload(filename="bad.exe", data=exe)
    results["reject_exe"] = {"ok": vr.ok, "error": vr.error}
    vr2 = validate_upload(
        filename="big.pdf", data=b"%PDF-1.4\n" + b"x" * (25 * 1024 * 1024 + 10)
    )
    results["reject_oversize"] = {"ok": vr2.ok, "error": (vr2.error or "")[:120]}

    pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    csv_data = b"a,b,c\n1,2,3\n"
    docx = ooxml(
        "word/document.xml",
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>hello</w:t></w:r></w:p></w:body></w:document>",
    )
    xlsx = ooxml(
        "xl/workbook.xml",
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"></workbook>',
    )

    uploads = []
    for fname, data, ctype in [
        ("sample.pdf", pdf, "application/pdf"),
        (
            "sample.docx",
            docx,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        (
            "sample.xlsx",
            xlsx,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        ("sample.csv", csv_data, "text/csv"),
    ]:
        payload, mh = multipart(
            [("files", fname, data, ctype)],
            {"scope": "chat", "conversation_id": conv},
        )
        st, resp = req("POST", "/documents/upload", data=payload, headers_extra=mh)
        print("upload", fname, st, resp[:180])
        uploads.append({"file": fname, "status": st, "body": resp[:240]})

    payload, mh = multipart(
        [("files", "x.exe", exe, "application/octet-stream")],
        {"scope": "chat", "conversation_id": conv},
    )
    st, resp = req("POST", "/documents/upload", data=payload, headers_extra=mh)
    results["api_reject_exe"] = {"status": st, "body": resp[:240]}

    st, resp = req("GET", f"/documents?conversation_id={conv}")
    docs = json.loads(resp).get("documents", []) if st == 200 else []
    results["listed"] = len(docs)
    results["statuses"] = [
        {"file": d["original_filename"], "status": d["status"], "id": d["id"]}
        for d in docs
    ]

    if docs:
        did = docs[0]["id"]
        for _ in range(20):
            st, resp = req("GET", f"/documents/{did}/status")
            status = json.loads(resp).get("status") if st == 200 else "err"
            print("poll", did, status)
            if status in {"ready", "failed"}:
                results["polled_status"] = status
                break
            time.sleep(2)

        did = docs[-1]["id"]
        st, resp = req("DELETE", f"/documents/{did}")
        results["delete_status"] = st
        results["delete_body"] = resp[:240]

    out = {"uploads": uploads, **results}
    Path("/tmp/ui_upload_test_results.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: out[k] for k in out if k != "uploads"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
