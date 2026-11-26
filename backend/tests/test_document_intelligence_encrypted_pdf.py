"""D7.4A — password-protected PDF rejection."""

from __future__ import annotations

import fitz

from app.document_intelligence.validation import inspect_pdf, validate_upload


def _make_password_pdf(password: str = "secret") -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Confidential invoice total 9999")
    # Encrypt with user password; empty owner password.
    perm = int(fitz.PDF_PERM_ACCESSIBILITY)
    data = doc.tobytes(
        encryption=fitz.PDF_ENCRYPT_AES_256,
        user_pw=password,
        owner_pw=password + "-owner",
        permissions=perm,
    )
    doc.close()
    return data


def _make_plain_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Open invoice")
    data = doc.tobytes()
    doc.close()
    return data


def test_password_pdf_detected():
    data = _make_password_pdf()
    pages, encrypted = inspect_pdf(data)
    assert encrypted is True


def test_password_pdf_rejected_by_validator():
    data = _make_password_pdf()
    result = validate_upload(filename="secret.pdf", data=data)
    assert result.ok is False
    assert "Password-protected" in (result.error or "")


def test_plain_pdf_still_accepted():
    data = _make_plain_pdf()
    result = validate_upload(filename="open.pdf", data=data)
    assert result.ok is True
    assert result.page_count == 1
