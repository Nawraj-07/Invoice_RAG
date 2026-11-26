"""API key hashing helpers."""

from __future__ import annotations

from app.document_intelligence.auth import generate_api_key, hash_api_key


def test_generate_and_hash_api_key():
    key = generate_api_key()
    assert key.startswith("cak_")
    h1 = hash_api_key(key)
    h2 = hash_api_key(key)
    assert h1 == h2
    assert h1 != hash_api_key(key + "x")
