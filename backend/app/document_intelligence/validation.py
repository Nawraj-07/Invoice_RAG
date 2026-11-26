"""Upload validation: size, extension, MIME, magic bytes, PDF page limits."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from app.core.config import settings

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".xlsx",
    ".csv",
    ".pptx",
    ".json",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".tiff",
    ".tif",
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif"}

DENIED_EXTENSIONS = {
    ".exe",
    ".msi",
    ".bat",
    ".cmd",
    ".ps1",
    ".dll",
    ".zip",
    ".rar",
    ".7z",
    ".tar",
    ".gz",
    ".docm",
    ".xlsm",
    ".pptm",
    ".dotm",
    ".xltm",
    ".potm",
    ".js",
    ".vbs",
    ".scr",
    ".com",
}

EXT_TO_MIME = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".json": "application/json",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
}


@dataclass
class ValidationResult:
    ok: bool
    mime_type: str
    extension: str
    page_count: int | None = None
    error: str | None = None


def _ext(filename: str) -> str:
    return Path(filename).suffix.lower()


def _is_pdf(data: bytes) -> bool:
    return data[:5] == b"%PDF-"


def _is_png(data: bytes) -> bool:
    return data[:8] == b"\x89PNG\r\n\x1a\n"


def _is_jpeg(data: bytes) -> bool:
    return data[:3] == b"\xff\xd8\xff"


def _is_tiff(data: bytes) -> bool:
    return data[:4] in (b"II*\x00", b"MM\x00*")


def _is_webp(data: bytes) -> bool:
    return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"


def validate_image_bytes(data: bytes, *, expected_ext: str) -> str | None:
    """Decode image; enforce dimension/pixel limits. Return error or None."""
    from PIL import Image

    # Decompression-bomb guard (Pillow raises DecompressionBombError).
    Image.MAX_IMAGE_PIXELS = int(settings.UPLOAD_MAX_IMAGE_PIXELS)
    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
        with Image.open(BytesIO(data)) as img:
            img.load()
            w, h = img.size
    except Image.DecompressionBombError:
        return "Image exceeds safe pixel limits (possible decompression bomb)."
    except Exception as exc:  # noqa: BLE001
        return f"Invalid or corrupt image: {exc}"

    max_edge = int(settings.UPLOAD_MAX_IMAGE_EDGE)
    if w > max_edge or h > max_edge:
        return f"Image dimensions {w}x{h} exceed {max_edge}px edge limit."
    if w * h > int(settings.UPLOAD_MAX_IMAGE_PIXELS):
        return "Image pixel count exceeds allowed maximum."
    if w < 1 or h < 1:
        return "Image has invalid dimensions."
    return None


def _is_json_text(data: bytes) -> bool:
    sample = data[:2048].lstrip()
    return sample[:1] in (b"{", b"[")


def _is_csv_text(data: bytes) -> bool:
    try:
        text = data[:4096].decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        try:
            text = data[:4096].decode("latin-1")
        except Exception:
            return False
    if "\x00" in text:
        return False
    return "," in text or "\t" in text or ";" in text or "\n" in text


def _is_ooxml(data: bytes, required_part: str) -> bool:
    if data[:2] != b"PK":
        return False
    try:
        with zipfile.ZipFile(BytesIO(data)) as zf:
            names = set(zf.namelist())
            if "[Content_Types].xml" not in names:
                return False
            # Reject macro-enabled OOXML
            for name in names:
                lower = name.lower()
                if "vbaProject" in lower or lower.endswith(".bin") and "macrosheet" in lower:
                    return False
            return any(required_part in n for n in names)
    except zipfile.BadZipFile:
        return False


def inspect_pdf(data: bytes) -> tuple[int, bool]:
    """Return (page_count, is_encrypted). Does not attempt password bypass."""
    import fitz  # PyMuPDF

    doc = fitz.open(stream=data, filetype="pdf")
    try:
        encrypted = bool(getattr(doc, "is_encrypted", False) or getattr(doc, "needs_pass", False))
        if encrypted:
            # Authenticate with empty password; still encrypted → password required.
            try:
                auth = doc.authenticate("")
            except Exception:  # noqa: BLE001
                auth = 0
            if not auth:
                return 0, True
            # Empty password worked — treat as usable, not password-protected.
            encrypted = False
        return int(doc.page_count), encrypted
    finally:
        doc.close()


def count_pdf_pages(data: bytes) -> int:
    pages, encrypted = inspect_pdf(data)
    if encrypted:
        raise ValueError("PDF is password-protected.")
    return pages


def validate_upload(
    *,
    filename: str,
    data: bytes,
    declared_mime: str | None = None,
) -> ValidationResult:
    if not data:
        return ValidationResult(False, "", "", error="Empty file.")

    if len(data) > settings.UPLOAD_MAX_FILE_BYTES:
        return ValidationResult(
            False,
            "",
            "",
            error=f"File exceeds {settings.UPLOAD_MAX_FILE_BYTES} bytes.",
        )

    ext = _ext(filename)
    if not ext:
        return ValidationResult(False, "", "", error="Missing file extension.")
    if ext in DENIED_EXTENSIONS:
        return ValidationResult(False, "", ext, error=f"Rejected format: {ext}")
    if ext not in ALLOWED_EXTENSIONS:
        return ValidationResult(False, "", ext, error=f"Unsupported format: {ext}")

    expected_mime = EXT_TO_MIME[ext]
    declared = (declared_mime or "").split(";")[0].strip().lower()
    if declared:
        allowed_declared = {expected_mime, "application/octet-stream"}
        if ext in {".csv", ".json"}:
            allowed_declared.add("text/plain")
        # Images: also accept generic image/* only when it matches family
        if ext in IMAGE_EXTENSIONS:
            if declared not in allowed_declared and declared != expected_mime:
                return ValidationResult(
                    False,
                    expected_mime,
                    ext,
                    error=f"MIME type mismatch: got {declared}, expected {expected_mime}.",
                )
        elif declared not in allowed_declared:
            # Soft for non-images historically; still require magic below
            pass

    page_count: int | None = None
    magic_ok = False

    if ext == ".pdf":
        magic_ok = _is_pdf(data)
        if magic_ok:
            try:
                page_count, encrypted = inspect_pdf(data)
            except Exception as exc:  # noqa: BLE001
                return ValidationResult(
                    False, expected_mime, ext, error=f"Invalid PDF: {exc}"
                )
            if encrypted:
                return ValidationResult(
                    False,
                    expected_mime,
                    ext,
                    error="Password-protected PDFs are not supported.",
                )
            if page_count > settings.UPLOAD_MAX_PDF_PAGES:
                return ValidationResult(
                    False,
                    expected_mime,
                    ext,
                    page_count=page_count,
                    error=f"PDF exceeds {settings.UPLOAD_MAX_PDF_PAGES} pages.",
                )
    elif ext == ".docx":
        magic_ok = _is_ooxml(data, "word/")
    elif ext == ".xlsx":
        magic_ok = _is_ooxml(data, "xl/")
    elif ext == ".pptx":
        magic_ok = _is_ooxml(data, "ppt/")
    elif ext in {".jpg", ".jpeg"}:
        magic_ok = _is_jpeg(data)
    elif ext == ".png":
        magic_ok = _is_png(data)
    elif ext == ".webp":
        magic_ok = _is_webp(data)
    elif ext in {".tiff", ".tif"}:
        magic_ok = _is_tiff(data)
    elif ext == ".json":
        magic_ok = _is_json_text(data)
    elif ext == ".csv":
        magic_ok = _is_csv_text(data)

    if not magic_ok:
        return ValidationResult(
            False,
            expected_mime,
            ext,
            error="File signature does not match extension.",
        )

    if ext in IMAGE_EXTENSIONS:
        img_err = validate_image_bytes(data, expected_ext=ext)
        if img_err:
            return ValidationResult(False, expected_mime, ext, error=img_err)
        page_count = 1

    return ValidationResult(
        ok=True,
        mime_type=expected_mime,
        extension=ext,
        page_count=page_count,
    )


def validate_batch_limits(file_sizes: list[int]) -> str | None:
    if len(file_sizes) > settings.UPLOAD_MAX_FILES_PER_BATCH:
        return f"Batch exceeds {settings.UPLOAD_MAX_FILES_PER_BATCH} files."
    total = sum(file_sizes)
    if total > settings.UPLOAD_MAX_BATCH_BYTES:
        return f"Batch exceeds {settings.UPLOAD_MAX_BATCH_BYTES} bytes."
    return None
