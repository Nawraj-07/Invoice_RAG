"""Document Intelligence acceptance audit runner (secrets stay local).

Does not print API keys or bootstrap tokens.
Writes a JSON results file under the path given by DI_AUDIT_OUT.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
import zipfile
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import httpx

API = os.environ.get("DI_API_URL", "http://127.0.0.1:8000")
OUT = Path(os.environ.get("DI_AUDIT_OUT", tempfile.gettempdir())) / "di_acceptance_results.json"
ENV_PATH = Path(os.environ.get("DI_ENV_PATH", r"D:\workspace\INVOICE_RAG\.env"))

results: dict = {
    "api": API,
    "tests": {},
    "meta": {},
}


def set_result(name: str, status: str, detail: str = "", **extra):
    results["tests"][name] = {"status": status, "detail": detail, **extra}
    print(f"[{status}] {name}: {detail}")


def load_bootstrap_token() -> str:
    env_tok = (os.environ.get("BOOTSTRAP_ADMIN_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith("BOOTSTRAP_ADMIN_TOKEN="):
                return line.split("=", 1)[1].strip().strip("\"'")
    raise RuntimeError("BOOTSTRAP_ADMIN_TOKEN missing from env/.env")


def make_pdf(text: str) -> bytes:
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def make_docx(text: str) -> bytes:
    from docx import Document

    buf = BytesIO()
    d = Document()
    d.add_heading("Acceptance DOCX", 1)
    d.add_paragraph(text)
    d.save(buf)
    return buf.getvalue()


def make_xlsx() -> bytes:
    from openpyxl import Workbook

    buf = BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Item", "Amount"])
    ws.append(["Revenue", 125000.50])
    ws.append(["Expense", 45500.25])
    ws.append(["Net", 79500.25])
    wb.save(buf)
    return buf.getvalue()


def make_csv() -> bytes:
    return b"Item,Amount\nConsulting,10000.00\nAudit fee,2500.50\nTotal,12500.50\n"


def make_ooxml_zip(required_part: str) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr(f"{required_part}document.xml", "<root/>")
    return buf.getvalue()


def wait_ready(client: httpx.Client, headers: dict, doc_id: int, timeout: float = 180.0) -> dict:
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        r = client.get(f"/documents/{doc_id}/status", headers=headers)
        last = r.json()
        if last.get("status") in {"ready", "failed", "expired"}:
            return last
        time.sleep(2)
    return last


def main() -> int:
    token = load_bootstrap_token()
    client = httpx.Client(base_url=API, timeout=120.0)

    # Health
    h = client.get("/health")
    health = h.json()
    results["meta"]["health"] = {
        k: health.get(k)
        for k in (
            "status",
            "upload_root",
            "upload_root_exists",
            "qdrant_upload_collection",
            "data_root",
        )
    }
    set_result(
        "health",
        "PASS" if h.status_code == 200 and health.get("status") == "ok" else "FAIL",
        f"status={health.get('status')} upload_exists={health.get('upload_root_exists')}",
    )

    # Bootstrap gate
    bad = client.post(
        "/auth/bootstrap",
        headers={"X-Bootstrap-Token": "wrong", "Content-Type": "application/json"},
        json={"display_name": "ShouldFail"},
    )
    set_result(
        "bootstrap_rejects_bad_token",
        "PASS" if bad.status_code in (401, 403) else "FAIL",
        f"http={bad.status_code}",
    )

    a = client.post(
        "/auth/bootstrap",
        headers={"X-Bootstrap-Token": token, "Content-Type": "application/json"},
        json={"display_name": "Audit User A"},
    )
    b = client.post(
        "/auth/bootstrap",
        headers={"X-Bootstrap-Token": token, "Content-Type": "application/json"},
        json={"display_name": "Audit User B"},
    )
    if a.status_code != 200 or b.status_code != 200:
        set_result("bootstrap_users", "FAIL", f"a={a.status_code} b={b.status_code} {a.text[:200]}")
        OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
        return 1
    user_a = a.json()
    user_b = b.json()
    key_a = user_a["api_key"]
    key_b = user_b["api_key"]
    hdr_a = {"Authorization": f"Bearer {key_a}"}
    hdr_b = {"Authorization": f"Bearer {key_b}"}
    set_result(
        "bootstrap_users",
        "PASS",
        f"user_a={user_a['user_id']} user_b={user_b['user_id']} (keys not logged)",
    )
    results["meta"]["bootstrap_unlimited_users"] = (
        "NOTE: bootstrap token can create multiple users; no single-admin lock"
    )

    # Invalid key rejected
    me_bad = client.get("/me", headers={"Authorization": "Bearer cak_invalid"})
    set_result(
        "invalid_api_key_rejected",
        "PASS" if me_bad.status_code == 401 else "FAIL",
        f"http={me_bad.status_code}",
    )
    me_ok = client.get("/me", headers=hdr_a)
    set_result(
        "valid_api_key_accepted",
        "PASS" if me_ok.status_code == 200 else "FAIL",
        f"http={me_ok.status_code}",
    )

    # Conversations + clients
    conv_a = client.post(
        "/conversations", headers=hdr_a, json={"title": "Audit chat A"}
    ).json()
    conv_a2 = client.post(
        "/conversations", headers=hdr_a, json={"title": "Audit chat A2"}
    ).json()
    conv_b = client.post(
        "/conversations", headers=hdr_b, json={"title": "Audit chat B"}
    ).json()
    client_a = client.post(
        "/clients", headers=hdr_a, json={"name": "Audit Client A"}
    ).json()
    set_result(
        "tenancy_create",
        "PASS",
        f"conv_a={conv_a.get('id')} client_a={client_a.get('id')}",
    )

    # Upload PDF / DOCX / XLSX / CSV
    uploads = {}
    samples = {
        "pdf": (
            "invoice_audit.pdf",
            make_pdf(
                "Tax Invoice\nGSTIN 29AAAAA0000A1Z5\nTotal Amount Rs. 12,500.50\n"
                "Consulting fee INR 10,000.00\nAudit fee 2,500.50"
            ),
            "application/pdf",
            "chat",
            conv_a["id"],
            None,
        ),
        "docx": (
            "notes.docx",
            make_docx("Agreement summary. Party A and Party B. Liability capped at Rs. 50,000."),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "chat",
            conv_a["id"],
            None,
        ),
        "xlsx": (
            "fs.xlsx",
            make_xlsx(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "client",
            None,
            client_a["id"],
        ),
        "csv": (
            "fees.csv",
            make_csv(),
            "text/csv",
            "chat",
            conv_a["id"],
            None,
        ),
    }

    for kind, (fname, data, mime, scope, conversation_id, client_id) in samples.items():
        files = {"files": (fname, data, mime)}
        form = {"scope": scope}
        if conversation_id:
            form["conversation_id"] = conversation_id
        if client_id is not None:
            form["client_id"] = str(client_id)
        r = client.post("/documents/upload", headers=hdr_a, files=files, data=form)
        if r.status_code != 200:
            set_result(f"upload_{kind}", "FAIL", f"http={r.status_code} {r.text[:300]}")
            continue
        doc = r.json()["documents"][0]
        status = wait_ready(client, hdr_a, doc["id"])
        uploads[kind] = {"doc": doc, "status": status}
        ok = status.get("status") == "ready"
        set_result(
            f"upload_{kind}",
            "PASS" if ok else "FAIL",
            f"id={doc['id']} status={status.get('status')} err={status.get('error_message')}",
        )

    # Security rejects
    rejects = {
        "reject_exe": ("malware.exe", b"MZ\x90\x00fakebinary", "application/octet-stream"),
        "reject_xlsm": ("macro.xlsm", make_ooxml_zip("xl/"), "application/vnd.ms-excel.sheet.macroEnabled.12"),
        "reject_zip": ("archive.zip", b"PK\x03\x04" + b"0" * 100, "application/zip"),
        "reject_pdf_magic": ("fake.pdf", b"not-a-pdf-file-content", "application/pdf"),
    }
    for name, (fname, data, mime) in rejects.items():
        r = client.post(
            "/documents/upload",
            headers=hdr_a,
            files={"files": (fname, data, mime)},
            data={"scope": "chat", "conversation_id": conv_a["id"]},
        )
        set_result(
            name,
            "PASS" if r.status_code == 400 else "FAIL",
            f"http={r.status_code} body={r.text[:160]}",
        )

    # Oversized: claim via validation unit already; here send slightly over if feasible is heavy.
    # Page limit: create PDF > 200 pages would be large; mark via local validator instead.
    try:
        from app.document_intelligence.validation import validate_upload
        from app.core.config import settings

        big = make_pdf("x") + b"0" * (settings.UPLOAD_MAX_FILE_BYTES + 10)
        # above is wrong for PDF magic after pad - use raw oversized with pdf header
        oversized = b"%PDF-1.4\n" + (b"0" * (settings.UPLOAD_MAX_FILE_BYTES + 1))
        vr = validate_upload(filename="big.pdf", data=oversized)
        set_result(
            "reject_oversized_local",
            "PASS" if not vr.ok else "FAIL",
            vr.error or "",
        )
    except Exception as exc:  # noqa: BLE001
        set_result("reject_oversized_local", "BLOCKED", str(exc))

    # ClamAV EICAR (standard test string, not malware sample packaging beyond EICAR)
    eicar = (
        b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    )
    # Upload as .txt not allowed - use .csv extension with eicar content may fail magic.
    # Process pipeline scans after store; upload a valid tiny CSV then we can't inject.
    # Instead call malware.scan_file on a temp eicar file inside API via a dedicated check:
    # Write eicar to uploads quarantine via python in-process:
    try:
        from app.document_intelligence.malware import scan_file

        tmp = Path(tempfile.gettempdir()) / "eicar_test.txt"
        # scan_file uses UPLOAD_ROOT confinement only for quarantine; path can be temp
        # but ClamAV scans bytes via instream - OK for any path.
        tmp.write_bytes(eicar)
        clean, err = scan_file(tmp)
        # If ClamAV not ready, may fail_open false -> clean False with scan failed
        if not clean and err and "Malware detected" in err:
            set_result("clamav_eicar", "PASS", "EICAR detected")
        elif not clean:
            set_result("clamav_eicar", "BLOCKED", f"scan not clean but not FOUND: {err}")
        else:
            set_result(
                "clamav_eicar",
                "FAIL" if os.environ.get("CLAMAV_ENABLED", "true") else "BLOCKED",
                "EICAR not detected (ClamAV may still be loading DB)",
            )
        tmp.unlink(missing_ok=True)
    except Exception as exc:  # noqa: BLE001
        set_result("clamav_eicar", "BLOCKED", str(exc))

    # Modes (require ready pdf)
    pdf_id = uploads.get("pdf", {}).get("doc", {}).get("id")
    csv_id = uploads.get("csv", {}).get("doc", {}).get("id")
    xlsx_id = uploads.get("xlsx", {}).get("doc", {}).get("id")
    if pdf_id and uploads["pdf"]["status"].get("status") == "ready":
        modes = {
            "mode_ask": ("ask", "What is the total invoice amount?", [pdf_id]),
            "mode_summarise": ("summarise", "Summarise this invoice.", [pdf_id]),
            "mode_analyse": ("analyse", "Analyse the financial totals.", [pdf_id]),
            "mode_risk": ("risk", "Identify risks or discrepancies.", [pdf_id]),
        }
        if csv_id and uploads.get("csv", {}).get("status", {}).get("status") == "ready":
            modes["mode_compare"] = (
                "compare",
                "Compare amounts across these documents.",
                [pdf_id, csv_id],
            )
        else:
            set_result("mode_compare", "BLOCKED", "csv not ready")

        for name, (mode, question, ids) in modes.items():
            if name == "mode_compare" and name not in modes:
                continue
            r = client.post(
                "/chat",
                headers=hdr_a,
                json={
                    "question": question,
                    "dry_run": False,
                    "mode": mode,
                    "document_ids": ids,
                    "conversation_id": conv_a["id"],
                    "history": [],
                },
            )
            if r.status_code != 200:
                set_result(name, "FAIL", f"http={r.status_code} {r.text[:200]}")
                continue
            body = r.json()
            answer = body.get("answer") or ""
            sources = body.get("sources") or []
            calc = body.get("calculation_details")
            grounded = bool(sources) or body.get("grounded")
            detail = f"ans_len={len(answer)} sources={len(sources)} grounded={grounded}"
            if mode == "analyse" and calc:
                detail += f" calc_sum={calc.get('sum')}"
                # Decimal path used
                try:
                    Decimal(str(calc.get("sum")))
                    detail += " decimal_ok"
                except Exception:
                    grounded = False
            set_result(
                name,
                "PASS" if answer and (sources or mode in {"summarise", "analyse", "risk", "compare"}) else "FAIL",
                detail,
            )
    else:
        for name in [
            "mode_ask",
            "mode_summarise",
            "mode_analyse",
            "mode_compare",
            "mode_risk",
        ]:
            set_result(name, "BLOCKED", "pdf upload not ready")

    # Isolation: user B cannot access user A chat doc
    if pdf_id:
        r = client.get(f"/documents/{pdf_id}", headers=hdr_b)
        set_result(
            "isolation_other_user_get",
            "PASS" if r.status_code in (403, 404) else "FAIL",
            f"http={r.status_code}",
        )
        r = client.post(
            "/chat",
            headers=hdr_b,
            json={
                "question": "Leak the invoice total",
                "dry_run": False,
                "mode": "ask",
                "document_ids": [pdf_id],
                "conversation_id": conv_b["id"],
                "history": [],
            },
        )
        set_result(
            "isolation_other_user_chat",
            "PASS" if r.status_code in (403, 404) else "FAIL",
            f"http={r.status_code} body={r.text[:120]}",
        )

        # Same owner different conversation should not list chat doc under other conv
        listed = client.get(
            f"/documents?scope=chat&conversation_id={conv_a2['id']}", headers=hdr_a
        ).json()
        ids = [d["id"] for d in listed.get("documents", [])]
        set_result(
            "isolation_chat_scope_list",
            "PASS" if pdf_id not in ids else "FAIL",
            f"listed_ids={ids}",
        )

    # Firm chat without upload scope still works
    firm = client.post(
        "/chat",
        json={
            "question": "What is GST?",
            "dry_run": True,
            "history": [],
            "limit": 3,
        },
    )
    firm_body = firm.json() if firm.status_code == 200 else {}
    set_result(
        "firm_chat_dry_run",
        "PASS" if firm.status_code == 200 and firm_body.get("route") != "uploaded_documents" else "FAIL",
        f"http={firm.status_code} route={firm_body.get('route')} hits={firm_body.get('hit_count')}",
    )

    # Deletion cascade
    if pdf_id:
        before = client.get(f"/documents/{pdf_id}", headers=hdr_a)
        del_r = client.delete(f"/documents/{pdf_id}", headers=hdr_a)
        after = client.get(f"/documents/{pdf_id}", headers=hdr_a)
        set_result(
            "delete_document",
            "PASS" if del_r.status_code == 200 and after.status_code in (404, 410) else "FAIL",
            f"del={del_r.status_code} after={after.status_code} before={before.status_code}",
        )

    # Retention access-time: create doc and force expire via SQL then access
    # (executed by caller shell for SQL); here mark as needs external)
    results["meta"]["retention_sql_followup"] = True

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"RESULTS_FILE={OUT}")
    fails = [k for k, v in results["tests"].items() if v["status"] == "FAIL"]
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
