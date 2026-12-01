"""Shared OpenAI client (connection reuse)."""

from __future__ import annotations

from openai import OpenAI

from app.core.config import settings

_client: OpenAI | None = None
_client_key: str | None = None


def get_openai_client(*, timeout: float = 120.0) -> OpenAI:
    """Return a process-wide OpenAI client keyed by API key + org/project + timeout."""
    global _client, _client_key
    org = (settings.OPENAI_ORGANIZATION or "").strip() or None
    project = (settings.OPENAI_PROJECT or "").strip() or None
    key = f"{settings.OPENAI_API_KEY}|{org}|{project}|{timeout}"
    if _client is None or _client_key != key:
        kwargs: dict = {
            "api_key": settings.OPENAI_API_KEY,
            "timeout": timeout,
        }
        if org:
            kwargs["organization"] = org
        if project:
            kwargs["project"] = project
        _client = OpenAI(**kwargs)
        _client_key = key
    return _client


def reset_openai_client() -> None:
    """Test helper to clear the singleton."""
    global _client, _client_key
    _client = None
    _client_key = None
