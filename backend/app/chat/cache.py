"""Optional Redis exact-match response cache for firm chat answers."""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

_redis = None
_redis_failed = False


def _client():
    global _redis, _redis_failed
    if _redis_failed or not settings.CHAT_CACHE_ENABLED:
        return None
    if _redis is not None:
        return _redis
    try:
        import redis

        _redis = redis.Redis.from_url(
            settings.CHAT_CACHE_REDIS_URL or settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        _redis.ping()
        return _redis
    except Exception:
        logger.warning("chat cache redis unavailable; caching disabled for process")
        _redis_failed = True
        _redis = None
        return None


def _history_fingerprint(history: list[dict] | None) -> str:
    """Stable short digest of recent turns so multi-turn answers do not collide."""
    if not history:
        return ""
    parts: list[str] = []
    for item in history[-12:]:
        role = (item.get("role") or "").strip().lower()
        content = (item.get("content") or "").strip()
        if not role or not content:
            continue
        parts.append(f"{role}:{content[:240]}")
    if not parts:
        return ""
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def cache_key(
    question: str,
    *,
    route: str | None = None,
    limit: int = 3,
    history: list[dict] | None = None,
    conversation_id: str | None = None,
) -> str:
    # v2: history/conversation fingerprint — v1 ignored multi-turn context (P4).
    payload = {
        "q": (question or "").strip().lower(),
        "route": route or "",
        "limit": limit,
        "model": settings.CHAT_MODEL,
        "embed": settings.EMBEDDING_MODEL,
        "hist": _history_fingerprint(history),
        "conv": (conversation_id or "").strip(),
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return f"ca_agent:chat:v2:{digest}"


def get_cached_answer(key: str) -> dict[str, Any] | None:
    client = _client()
    if client is None:
        return None
    try:
        raw = client.get(key)
        if not raw:
            return None
        data = json.loads(raw)
        if isinstance(data, dict):
            data.setdefault("cache_hit", True)
            return data
    except Exception:
        logger.exception("chat cache get failed")
    return None


def set_cached_answer(key: str, payload: dict[str, Any]) -> None:
    client = _client()
    if client is None:
        return
    try:
        # Do not cache debug-heavy payloads or personalized upload answers.
        if payload.get("route") == "uploaded_documents":
            return
        ttl = max(30, int(settings.CHAT_CACHE_TTL_SECONDS))
        slim = {
            k: payload.get(k)
            for k in (
                "answer",
                "grounded",
                "model",
                "sources",
                "web_sources",
                "answer_type",
                "answer_source",
                "route",
                "confidence",
                "warnings",
                "calculation_details",
                "usage",
                "hit_count",
                "retrieval_skipped",
            )
            if k in payload
        }
        client.setex(key, ttl, json.dumps(slim, default=str))
    except Exception:
        logger.exception("chat cache set failed")
