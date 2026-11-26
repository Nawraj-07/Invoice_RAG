"""Vision-capable chat for uploaded images (OpenAI multimodal, server-side only)."""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path

from openai import OpenAI
from sqlalchemy.orm import Session

from app.core.config import settings
from app.document_intelligence.storage import resolve_stored_path
from app.models.uploaded_document import UploadedDocument, UploadedDocumentPage

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
IMAGE_MIMES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/tiff",
}


def is_image_document(doc: UploadedDocument) -> bool:
    mime = (doc.mime_type or "").split(";")[0].strip().lower()
    if mime in IMAGE_MIMES:
        return True
    ext = Path(doc.original_filename or "").suffix.lower()
    return ext in IMAGE_EXTENSIONS


def _client() -> OpenAI:
    return OpenAI(api_key=settings.OPENAI_API_KEY, timeout=180.0)


def _page_ocr_text(session: Session, doc_id: int, *, max_chars: int = 4000) -> str:
    pages = (
        session.query(UploadedDocumentPage)
        .filter(UploadedDocumentPage.uploaded_document_id == doc_id)
        .order_by(UploadedDocumentPage.page_number)
        .all()
    )
    text = "\n".join(p.text or "" for p in pages).strip()
    return text[:max_chars]


def _prepare_image_data_url(path: Path, mime: str) -> tuple[str, str]:
    """Return (data_url, note). Resizes large images for the API; never exposes disk paths."""
    from PIL import Image

    mime = (mime or "image/jpeg").split(";")[0].strip().lower()
    if mime not in IMAGE_MIMES:
        mime = "image/jpeg"

    with Image.open(path) as img:
        img = img.convert("RGB") if img.mode not in {"RGB", "L"} else img
        if img.mode == "L":
            img = img.convert("RGB")
        w, h = img.size
        max_edge = max(1, int(settings.VISION_MAX_EDGE_PX))
        scale = min(1.0, max_edge / float(max(w, h)))
        note = ""
        if scale < 1.0:
            nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
            img = img.resize((nw, nh), Image.Resampling.LANCZOS)
            note = f" (downscaled from {w}x{h} for vision)"
        buf = io.BytesIO()
        # Prefer JPEG for API payload size; keep PNG if source is PNG and small
        out_mime = "image/jpeg"
        img.save(buf, format="JPEG", quality=85, optimize=True)
        b64 = base64.standard_b64encode(buf.getvalue()).decode("ascii")
        return f"data:{out_mime};base64,{b64}", note


def answer_from_images(
    session: Session,
    *,
    question: str,
    documents: list[UploadedDocument],
    mode: str = "ask",
) -> dict:
    """Multimodal ask over authorized image uploads."""
    if not documents:
        raise ValueError("No image documents provided.")
    if len(documents) > settings.VISION_MAX_IMAGES_PER_REQUEST:
        raise ValueError(
            f"At most {settings.VISION_MAX_IMAGES_PER_REQUEST} images per request."
        )
    if not settings.OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY is not configured.")

    sources = []
    content: list[dict] = []
    ocr_notes: list[str] = []

    intro = (
        "You are a CA / accounting assistant. Answer using only the attached "
        "image(s) and any OCR text provided. Cite each claim with the image "
        "filename. If text or figures are unreadable, say so clearly — never invent "
        "GSTINs, invoice numbers, or amounts. Distinguish which image supports "
        "which part of the answer when multiple images are attached.\n\n"
        f"Question: {question.strip()}\n"
    )
    content.append({"type": "text", "text": intro})

    for doc in documents:
        path = resolve_stored_path(doc.stored_path)
        ocr = _page_ocr_text(session, doc.id)
        data_url, note = _prepare_image_data_url(path, doc.mime_type)
        label = doc.original_filename
        ocr_block = ocr if ocr else "(OCR extracted little or no text — rely on the image.)"
        content.append(
            {
                "type": "text",
                "text": f"Image: {label}{note}\nOCR text:\n{ocr_block}",
            }
        )
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": data_url, "detail": "high"},
            }
        )
        sources.append(
            {
                "document_id": doc.id,
                "path": label,
                "page": 1,
                "score": None,
                "snippet": (ocr[:300] if ocr else "[vision image attachment]"),
            }
        )
        if not ocr:
            ocr_notes.append(
                f"{label}: little OCR text; answer relies on vision of the image."
            )

    model = (settings.VISION_MODEL or settings.CHAT_MODEL).strip()
    resp = _client().chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "You analyse professional documents in images (invoices, GST "
                    "certificates, statements, screenshots). Be precise and refuse "
                    "to invent unreadable content."
                ),
            },
            {"role": "user", "content": content},
        ],
        temperature=0.2,
        max_tokens=1500,
    )
    answer = (resp.choices[0].message.content or "").strip()
    warnings = list(ocr_notes)
    if not answer:
        warnings.append("Vision model returned an empty answer.")
    return {
        "answer": answer,
        "answer_source": "uploaded_documents",
        "mode": mode or "ask",
        "sources": sources,
        "grounded": bool(sources and answer),
        "calculation": None,
        "warnings": warnings,
        "vision_model": model,
        "vision_used": True,
    }
