"""UPLOAD_ROOT path confinement."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.document_intelligence import storage


def test_store_and_resolve_within_root(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.settings, "UPLOAD_ROOT", tmp_path)
    path = storage.store_upload(
        user_id=1,
        document_id=42,
        original_filename="a b.pdf",
        data=b"%PDF-1.4 test",
    )
    assert path.exists()
    assert path.is_relative_to(tmp_path.resolve())
    resolved = storage.resolve_stored_path(str(path))
    assert resolved == path


def test_resolve_rejects_escape(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.settings, "UPLOAD_ROOT", tmp_path)
    outside = Path(__file__).resolve()
    with pytest.raises(ValueError):
        storage.resolve_stored_path(str(outside))
