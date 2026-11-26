"""D8.2 — image upload validation, vision helpers, mixed ask partitioning."""

from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from app.core.config import settings
from app.document_intelligence.analysis import run_document_mode
from app.document_intelligence.validation import validate_batch_limits, validate_upload
from app.document_intelligence.vision import is_image_document


def _png_bytes(size: tuple[int, int] = (64, 48), color=(40, 120, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _jpeg_bytes(size: tuple[int, int] = (64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 80, 40)).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _webp_bytes(size: tuple[int, int] = (64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (80, 180, 90)).save(buf, format="WEBP", quality=80)
    return buf.getvalue()


def test_jpg_accepted():
    data = _jpeg_bytes()
    result = validate_upload(filename="photo.jpg", data=data)
    assert result.ok is True
    assert result.mime_type == "image/jpeg"
    assert result.page_count == 1


def test_jpeg_accepted():
    result = validate_upload(filename="scan.jpeg", data=_jpeg_bytes())
    assert result.ok is True
    assert result.mime_type == "image/jpeg"


def test_png_accepted():
    result = validate_upload(filename="shot.png", data=_png_bytes())
    assert result.ok is True
    assert result.mime_type == "image/png"


def test_webp_accepted():
    result = validate_upload(filename="cert.webp", data=_webp_bytes())
    assert result.ok is True
    assert result.mime_type == "image/webp"


def test_invalid_image_rejected():
    result = validate_upload(filename="bad.png", data=b"this is not an image")
    assert result.ok is False
    assert "signature" in (result.error or "").lower()


def test_fake_image_extension_rejected():
    # PDF magic with .png extension
    result = validate_upload(filename="fake.png", data=b"%PDF-1.4 fake")
    assert result.ok is False


def test_mime_mismatch_rejected():
    result = validate_upload(
        filename="shot.png",
        data=_png_bytes(),
        declared_mime="image/jpeg",
    )
    assert result.ok is False
    assert "mismatch" in (result.error or "").lower()


def test_oversized_image_rejected(monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_MAX_FILE_BYTES", 200)
    data = _png_bytes((200, 200))
    assert len(data) > 200
    result = validate_upload(filename="big.png", data=data)
    assert result.ok is False
    assert "exceeds" in (result.error or "").lower()


def test_batch_file_count_limit():
    err = validate_batch_limits([10] * 11)
    assert err is not None
    assert "files" in err.lower()


def test_batch_combined_size_limit(monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_MAX_BATCH_BYTES", 1000)
    err = validate_batch_limits([600, 500])
    assert err is not None
    assert "bytes" in err.lower() or "Batch" in (err or "")


def test_svg_and_gif_not_allowed():
    assert validate_upload(filename="x.svg", data=b"<svg></svg>").ok is False
    assert validate_upload(filename="x.gif", data=b"GIF89a").ok is False


def test_is_image_document_helper():
    doc = SimpleNamespace(mime_type="image/png", original_filename="a.png")
    assert is_image_document(doc) is True
    doc2 = SimpleNamespace(mime_type="application/pdf", original_filename="a.pdf")
    assert is_image_document(doc2) is False


def test_run_document_mode_images_only_uses_vision():
    img = SimpleNamespace(
        id=11,
        mime_type="image/jpeg",
        original_filename="inv.jpg",
        stored_path="uploads/x.jpg",
    )
    session = MagicMock()

    vision_payload = {
        "answer": "Invoice number INV-100 from inv.jpg",
        "answer_source": "uploaded_documents",
        "mode": "ask",
        "sources": [
            {
                "document_id": 11,
                "path": "inv.jpg",
                "page": 1,
                "score": None,
                "snippet": "[vision]",
            }
        ],
        "grounded": True,
        "calculation": None,
        "warnings": [],
        "vision_model": "gpt-4o-mini",
        "vision_used": True,
    }

    with (
        patch(
            "app.document_intelligence.analysis._doc_meta",
            return_value={11: img},
        ),
        patch(
            "app.document_intelligence.analysis.answer_from_images",
            return_value=vision_payload,
        ) as mocked,
    ):
        result = run_document_mode(
            session,
            mode="ask",
            question="What is the invoice number?",
            document_ids=[11],
            owner_user_id=1,
        )
        mocked.assert_called_once()
        assert result["vision_used"] is True
        assert "INV-100" in result["answer"]
        assert result["sources"][0]["path"] == "inv.jpg"


def test_run_document_mode_mixed_pdf_and_image():
    pdf = SimpleNamespace(
        id=1,
        mime_type="application/pdf",
        original_filename="a.pdf",
        stored_path="uploads/a.pdf",
    )
    img = SimpleNamespace(
        id=2,
        mime_type="image/png",
        original_filename="b.png",
        stored_path="uploads/b.png",
    )
    session = MagicMock()

    vision_payload = {
        "answer": "GSTIN from image b.png is 22AAAAA0000A1Z5",
        "answer_source": "uploaded_documents",
        "mode": "ask",
        "sources": [
            {
                "document_id": 2,
                "path": "b.png",
                "page": 1,
                "score": None,
                "snippet": "[vision]",
            }
        ],
        "grounded": True,
        "calculation": None,
        "warnings": [],
        "vision_model": "gpt-4o-mini",
        "vision_used": True,
    }

    with (
        patch(
            "app.document_intelligence.analysis._doc_meta",
            return_value={1: pdf, 2: img},
        ),
        patch(
            "app.document_intelligence.analysis.answer_from_images",
            return_value=vision_payload,
        ),
        patch(
            "app.document_intelligence.analysis.search_upload_chunks",
            return_value=[
                {
                    "uploaded_document_id": 1,
                    "filename": "a.pdf",
                    "page_number": 1,
                    "score": 0.9,
                    "text": "Invoice total Rs. 500",
                }
            ],
        ),
        patch(
            "app.document_intelligence.analysis._llm_interpret",
            return_value="From PDF a.pdf the total is Rs. 500",
        ),
        patch(
            "app.document_intelligence.analysis._page_text",
            return_value="Invoice total Rs. 500",
        ),
    ):
        result = run_document_mode(
            session,
            mode="ask",
            question="Compare the PDF and image",
            document_ids=[1, 2],
            owner_user_id=1,
        )
        assert result.get("vision_used") is True
        assert "From text documents" in result["answer"]
        assert "From image attachments" in result["answer"]
        paths = {s["path"] for s in result["sources"]}
        assert "a.pdf" in paths
        assert "b.png" in paths


def test_existing_pdf_still_accepted():
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "OK")
    data = doc.tobytes()
    doc.close()
    result = validate_upload(filename="ok.pdf", data=data)
    assert result.ok is True
