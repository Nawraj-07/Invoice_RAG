"""Private file storage under UPLOAD_ROOT (never D:\\data)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from app.core.config import settings

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def upload_root() -> Path:
    root = Path(settings.UPLOAD_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    (root / "quarantine").mkdir(parents=True, exist_ok=True)
    return root


def safe_filename(name: str) -> str:
    base = Path(name).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._") or "file"
    return cleaned[:200]


def document_dir(user_id: int, document_id: int) -> Path:
    path = upload_root() / str(user_id) / str(document_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def store_upload(
    *,
    user_id: int,
    document_id: int,
    original_filename: str,
    data: bytes,
) -> Path:
    dest_dir = document_dir(user_id, document_id)
    dest = dest_dir / safe_filename(original_filename)
    # Avoid clobbering if same name
    if dest.exists():
        dest = dest_dir / f"{document_id}_{safe_filename(original_filename)}"
    dest.write_bytes(data)
    resolved = dest.resolve()
    if not resolved.is_relative_to(upload_root().resolve()):
        dest.unlink(missing_ok=True)
        raise ValueError("Refusing path outside UPLOAD_ROOT.")
    return resolved


def resolve_stored_path(stored_path: str) -> Path:
    path = Path(stored_path).resolve()
    if not path.is_relative_to(upload_root().resolve()):
        raise ValueError("Stored path escapes UPLOAD_ROOT.")
    return path


def delete_document_files(user_id: int, document_id: int) -> None:
    path = upload_root() / str(user_id) / str(document_id)
    if path.exists() and path.is_relative_to(upload_root().resolve()):
        shutil.rmtree(path, ignore_errors=True)


def quarantine_file(src: Path, reason: str) -> Path:
    qdir = upload_root() / "quarantine"
    qdir.mkdir(parents=True, exist_ok=True)
    dest = qdir / f"{src.stem}_{reason[:40]}{src.suffix}"
    try:
        shutil.move(str(src), str(dest))
    except OSError:
        dest = src
    return dest
