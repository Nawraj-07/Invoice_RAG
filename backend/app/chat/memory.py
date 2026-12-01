"""Server-side conversation message persistence and history summarization."""

from __future__ import annotations

import logging
import threading
import time
import uuid

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.chat.tokens import (
    clean_history_messages,
    estimate_tokens,
    normalize_history,
)
from app.core.config import settings
from app.core.openai_client import get_openai_client
from app.document_intelligence.access import require_conversation_access
from app.models.conversation import ConversationMessage

logger = logging.getLogger(__name__)

_SUMMARY_MARKER = "[Prior context summary]"
_RECENT_KEEP = 4
# Allow older turns to reach summarization before final budget trim.
_SUMMARY_INPUT_TURNS = 24
_TURN_DEDUPE_TTL_SEC = 15 * 60
_turn_dedupe_lock = threading.Lock()
_turn_dedupe_local: dict[str, float] = {}
_turn_dedupe_redis = None
_turn_dedupe_redis_failed = False


def _turn_dedupe_key(
    conversation_id: uuid.UUID,
    role: str,
    client_turn_id: str,
) -> str:
    return f"ca_agent:chat_turn:v1:{conversation_id}:{role}:{client_turn_id}"


def _turn_dedupe_redis_client():
    global _turn_dedupe_redis, _turn_dedupe_redis_failed
    if _turn_dedupe_redis_failed:
        return None
    if _turn_dedupe_redis is not None:
        return _turn_dedupe_redis
    try:
        import redis

        client = redis.Redis.from_url(
            settings.CHAT_CACHE_REDIS_URL or settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        client.ping()
        _turn_dedupe_redis = client
        return client
    except Exception:
        _turn_dedupe_redis_failed = True
        _turn_dedupe_redis = None
        logger.debug("turn dedupe redis unavailable; using process-local map")
        return None


def _claim_client_turn(key: str) -> bool:
    """Return True if this turn id is newly claimed (should persist).

    Uses Redis SET NX when available; otherwise a process-local TTL map.
    Without ``client_turn_id`` callers skip this path entirely.
    """
    now = time.time()
    client = _turn_dedupe_redis_client()
    if client is not None:
        try:
            created = client.set(key, "1", nx=True, ex=_TURN_DEDUPE_TTL_SEC)
            if created:
                return True
            if created is False:
                return False
        except Exception:
            logger.debug("turn dedupe redis set failed; falling back to local")

    with _turn_dedupe_lock:
        # Drop expired entries opportunistically.
        expired = [k for k, exp in _turn_dedupe_local.items() if exp <= now]
        for k in expired:
            _turn_dedupe_local.pop(k, None)
        exp = _turn_dedupe_local.get(key)
        if exp is not None and exp > now:
            return False
        _turn_dedupe_local[key] = now + _TURN_DEDUPE_TTL_SEC
        return True


def persist_turn(
    session: Session,
    *,
    conversation_id: uuid.UUID,
    role: str,
    content: str,
    user_id: int,
    client_turn_id: str | None = None,
) -> bool:
    """Append one turn. Requires the caller to own ``conversation_id``.

    When ``client_turn_id`` is provided, repeated retries with the same id
    skip insertion (role-scoped). Message text alone is never the dedupe key.

    Returns True when a row was written (or would write if enabled), False when
    skipped as a duplicate claim.
    """
    # Ownership before any write path / dedupe side effects that gate DB writes.
    require_conversation_access(session, user_id, conversation_id)

    if not settings.CONVERSATION_PERSIST_ENABLED:
        return False
    role_n = (role or "").strip().lower()
    text = (content or "").strip()
    if role_n not in {"user", "assistant"} or not text:
        return False

    turn_id = (client_turn_id or "").strip()
    if turn_id:
        key = _turn_dedupe_key(conversation_id, role_n, turn_id[:128])
        if not _claim_client_turn(key):
            return False

    try:
        session.add(
            ConversationMessage(
                conversation_id=conversation_id,
                role=role_n,
                content=text[:20000],
            )
        )
        session.commit()
        return True
    except SQLAlchemyError:
        session.rollback()
        logger.exception("failed to persist conversation message")
        # Propagate so callers can map to 503 — never rewrite as 404.
        raise
    except Exception:
        session.rollback()
        logger.exception("failed to persist conversation message")
        return False


def load_persisted_history(
    session: Session,
    conversation_id: uuid.UUID,
    *,
    user_id: int,
    limit: int = 16,
) -> list[dict]:
    """Load recent turns. Requires the caller to own ``conversation_id``."""
    # Ownership before any message read — UUID possession is not enough.
    require_conversation_access(session, user_id, conversation_id)

    try:
        rows = (
            session.query(ConversationMessage)
            .filter(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.id.desc())
            .limit(limit)
            .all()
        )
    except SQLAlchemyError:
        logger.exception(
            "failed to load conversation messages conversation_id=%s",
            conversation_id,
        )
        raise
    rows = list(reversed(rows))
    return [{"role": r.role, "content": r.content} for r in rows]


def _dedupe_consecutive(messages: list[dict]) -> list[dict]:
    """Drop only consecutive exact duplicates (role+content). Not identity."""
    out: list[dict] = []
    for msg in messages:
        if (
            out
            and out[-1]["role"] == msg["role"]
            and out[-1]["content"] == msg["content"]
        ):
            continue
        out.append(msg)
    return out


def merge_history(
    client_history: list[dict] | None,
    persisted: list[dict] | None,
) -> list[dict]:
    """Merge client and server history with server as authority.

    Policy (messages lack stable shared IDs — no text-as-identity inventing):
    1. Sanitize roles/content on both sides.
    2. Server-persisted turns are always kept when present.
    3. Client may append only after an exact contiguous suffix/prefix overlap
       with the server history (aligned boundary).
    4. Single-turn overlap is not enough to append when the server has 2+
       turns (avoids forking after one shared message).
    5. If client is fully contained as a server suffix, keep server only.
    6. Unaligned / conflicting client history is ignored.
    7. When server is empty, client history is used (new/empty conversation).
    8. Length alone never decides the winner.

    Token budget / summarization still run later in orchestrate.
    """
    client = clean_history_messages(client_history)
    server = clean_history_messages(persisted)

    if not server:
        return _dedupe_consecutive(client)
    if not client:
        return _dedupe_consecutive(server)

    max_k = 0
    for k in range(1, min(len(server), len(client)) + 1):
        if server[-k:] == client[:k]:
            max_k = k

    # Client window is entirely already on the server (possibly stale/shorter).
    if max_k == len(client):
        return _dedupe_consecutive(server)

    # Aligned extension: require overlap covering the server tail with enough
    # confidence (full server, or at least two turns when server is longer).
    min_align = min(2, len(server))
    if max_k >= min_align:
        return _dedupe_consecutive(server + client[max_k:])

    # Conflicting or unaligned client payload — do not trust length.
    return _dedupe_consecutive(server)


def _extractive_summary(older: list[dict]) -> str:
    """Deterministic, non-inventive compression of older turns."""
    parts: list[str] = []
    for msg in older:
        role = msg.get("role") or "user"
        content = (msg.get("content") or "").strip()
        if content.startswith(_SUMMARY_MARKER):
            # Reuse prior summary text without re-wrapping nested markers.
            content = content[len(_SUMMARY_MARKER) :].strip()
        if not content:
            continue
        parts.append(f"{role}: {content[:240]}")
    blob = " | ".join(parts)
    return blob[:480]


def _finalize_with_summary_priority(messages: list[dict]) -> list[dict]:
    """Enforce turn/token budgets while preferring to keep a leading summary."""
    cleaned = clean_history_messages(messages)
    if not cleaned:
        return []

    budget = settings.TOKEN_BUDGET_HISTORY
    max_turns = settings.MAX_HISTORY_TURNS
    summary: dict | None = None
    rest = cleaned
    if cleaned[0]["content"].startswith(_SUMMARY_MARKER):
        summary = dict(cleaned[0])
        rest = cleaned[1:]

    keep_tail = max_turns - (1 if summary else 0)
    rest = list(rest[-keep_tail:]) if keep_tail > 0 else []

    def pack() -> list[dict]:
        return ([summary] if summary is not None else []) + rest

    def tokens(msgs: list[dict]) -> int:
        if not msgs:
            return 0
        return estimate_tokens("\n".join(m["content"] for m in msgs))

    def _shrink_text(content: str, ratio: float = 0.5) -> str:
        body = content
        marker = ""
        if content.startswith(_SUMMARY_MARKER):
            marker = _SUMMARY_MARKER + " "
            body = content[len(_SUMMARY_MARKER) :].strip()
        cut = max(48, int(len(body) * ratio))
        return (marker + body[:cut]).rstrip() + "…"

    # Leave headroom for recent turns: cap summary to ~half the budget first.
    if summary is not None:
        summary_budget = max(40, budget // 2)
        while tokens([summary]) > summary_budget and len(summary["content"]) > 96:
            summary = {
                "role": summary["role"],
                "content": _shrink_text(summary["content"]),
            }

    # Drop oldest recent turns before discarding the summary.
    while rest and tokens(pack()) > budget:
        rest.pop(0)

    out = pack()
    # If still over budget, shrink summary further, then drop oldest.
    while out and tokens(out) > budget:
        head = out[0]["content"]
        if head.startswith(_SUMMARY_MARKER) and len(head) > 96:
            out[0] = {
                "role": out[0]["role"],
                "content": _shrink_text(head),
            }
            continue
        out.pop(0)
    return out


def summarize_history_if_needed(
    history: list[dict] | None,
) -> list[dict]:
    """Summarize older turns when over budget, then enforce token limits.

    Order:
    1. Clean roles/content (no budget discard yet).
    2. Cap input turns for summarization window.
    3. If over budget, compress older turns into one summary + keep recent.
    4. Apply budget with summary-priority (or plain normalize when disabled).
    """
    hist = clean_history_messages(history)
    if not hist:
        return []

    hist = hist[-_SUMMARY_INPUT_TURNS:]

    if not settings.HISTORY_SUMMARY_ENABLED:
        return normalize_history(hist)

    budget = settings.TOKEN_BUDGET_HISTORY
    total = estimate_tokens("\n".join(m["content"] for m in hist))
    if total <= budget or len(hist) < 4:
        return normalize_history(hist)

    keep = hist[-_RECENT_KEEP:]
    older = hist[:-_RECENT_KEEP]
    if not older:
        return normalize_history(hist)

    # Avoid repeatedly re-summarizing an existing summary-only prefix.
    if (
        len(older) == 1
        and (older[0].get("content") or "").startswith(_SUMMARY_MARKER)
    ):
        return _finalize_with_summary_priority(older + keep)

    summary = _extractive_summary(older)
    if settings.OPENAI_API_KEY and estimate_tokens(
        "\n".join(f"{m['role']}: {m['content']}" for m in older)
    ) > 200:
        older_blob = "\n".join(f"{m['role']}: {m['content']}" for m in older)
        try:
            client = get_openai_client(timeout=30.0)
            response = client.chat.completions.create(
                model=settings.CHAT_MODEL_SIMPLE,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Summarize prior CA chat turns in <=120 words. "
                            "Keep entities, sections, and open questions. "
                            "Do not invent facts not present in the turns."
                        ),
                    },
                    {"role": "user", "content": older_blob[:6000]},
                ],
                temperature=0,
                max_tokens=180,
            )
            llm_summary = (response.choices[0].message.content or "").strip()
            if llm_summary:
                summary = llm_summary
        except Exception:
            # Keep extractive fallback — do not invent facts.
            pass

    compacted = [
        {"role": "assistant", "content": f"{_SUMMARY_MARKER} {summary}"}
    ] + keep
    return _finalize_with_summary_priority(compacted)
