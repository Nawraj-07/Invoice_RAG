"""One-shot D8.2 live verify: upload PNG → Ready → vision ask. Not part of CI."""

from __future__ import annotations

import io
import json
import time
import urllib.error
import urllib.request

from PIL import Image, ImageDraw, ImageFont

API = "http://127.0.0.1:8000"


def main() -> None:
    print("HEALTH", urllib.request.urlopen(API + "/health", timeout=10).read().decode()[:220])

    req = urllib.request.Request(
        API + "/conversations",
        data=json.dumps({"title": "D8.2 image verify"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    conv = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
    conv_id = conv["id"]
    print("CONV", conv_id)

    img = Image.new("RGB", (900, 500), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 28)
        font_sm = ImageFont.truetype("arial.ttf", 22)
    except Exception:
        font = ImageFont.load_default()
        font_sm = font
    draw.text((40, 40), "TAX INVOICE", fill=(0, 0, 0), font=font)
    draw.text((40, 100), "Invoice No: INV-D82-7788", fill=(0, 0, 0), font=font)
    draw.text((40, 150), "GSTIN: 27ABCDE1234F1Z5", fill=(0, 0, 0), font=font)
    draw.text((40, 200), "Total Amount: Rs. 15,750.00", fill=(0, 0, 0), font=font)
    draw.text((40, 260), "Vendor: Acme Traders Pvt Ltd", fill=(0, 0, 0), font=font_sm)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png = buf.getvalue()
    print("PNG_BYTES", len(png))

    boundary = "----D82Boundary7MA4YWxkTrZu0gW"
    body = b""

    def part(name: str, filename: str | None, data: bytes, ctype: str) -> None:
        nonlocal body
        body += f"--{boundary}\r\n".encode()
        if filename:
            body += (
                f'Content-Disposition: form-data; name="{name}"; '
                f'filename="{filename}"\r\n'
            ).encode()
            body += f"Content-Type: {ctype}\r\n\r\n".encode()
            body += data + b"\r\n"
        else:
            body += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
            body += data + b"\r\n"

    part("scope", None, b"chat", "text/plain")
    part("conversation_id", None, conv_id.encode(), "text/plain")
    part("files", "d82_invoice.png", png, "image/png")
    body += f"--{boundary}--\r\n".encode()

    req = urllib.request.Request(
        API + "/documents/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        up = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
    except urllib.error.HTTPError as exc:
        print("UPLOAD_FAIL", exc.code, exc.read().decode()[:800])
        raise

    if isinstance(up, dict) and "documents" in up:
        docs = up["documents"]
    elif isinstance(up, list):
        docs = up
    else:
        docs = [up]
    print("UPLOAD", json.dumps(docs, default=str)[:600])
    doc_id = docs[0]["id"]

    status = None
    st: dict = {}
    for i in range(90):
        st = json.loads(
            urllib.request.urlopen(
                API + f"/documents/{doc_id}/status", timeout=20
            ).read().decode()
        )
        status = st.get("status") or (st.get("document") or {}).get("status")
        err = st.get("error_message") or (st.get("document") or {}).get("error_message")
        print(f"POLL {i}: {status} {err or ''}")
        if status in ("ready", "failed", "expired"):
            break
        time.sleep(2)

    if status != "ready":
        print("NOT_READY", st)
        raise SystemExit(2)

    chat_body = {
        "question": "What is the invoice number and GSTIN shown in the attached image?",
        "conversation_id": conv_id,
        "document_ids": [doc_id],
        "mode": "ask",
        "dry_run": False,
    }
    req = urllib.request.Request(
        API + "/chat",
        data=json.dumps(chat_body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    chat = json.loads(urllib.request.urlopen(req, timeout=180).read().decode())
    print("ANSWER_SOURCE", chat.get("answer_source"))
    print("VISION_USED", chat.get("vision_used"))
    print("VISION_MODEL", chat.get("vision_model"))
    print("GROUNDED", chat.get("grounded"))
    print("SOURCES", chat.get("sources"))
    print("WARNINGS", chat.get("warnings"))
    print("ANSWER", (chat.get("answer") or "")[:1500])

    answer = (chat.get("answer") or "").upper()
    ok_inv = "INV-D82-7788" in answer or "INV-D82" in answer
    ok_gst = "27ABCDE1234F1Z5" in answer or "27ABCDE" in answer
    print("GROUNDING_CHECK", {"invoice": ok_inv, "gstin": ok_gst})
    if not (ok_inv and ok_gst and chat.get("vision_used")):
        raise SystemExit(3)

    req = urllib.request.Request(
        API + "/chat",
        data=json.dumps({"question": "What is GST?", "dry_run": True}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    firm = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
    print("FIRM_DRY_RUN_ROUTE", firm.get("route"), "hits", firm.get("hit_count"))
    print("LIVE_VERIFY_PASS")


if __name__ == "__main__":
    main()
