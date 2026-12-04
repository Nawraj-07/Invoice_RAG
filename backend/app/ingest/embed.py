"""OpenAI embedding helper with batching, retries, and exact query cache."""

from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict

from openai import RateLimitError, APIConnectionError, APITimeoutError

from app.chat.tokens import UsageAccumulator
from app.core.config import settings
from app.core.openai_client import get_openai_client
from app.core.openai_errors import format_openai_failure, is_quota_exhausted

_cache_lock = threading.Lock()
_embed_cache: OrderedDict[str, list[float]] = OrderedDict()
_cache_hits = 0
_cache_misses = 0


def _cache_key(text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"{settings.EMBEDDING_MODEL}|{settings.EMBEDDING_DIMS}|{digest}"


def clear_embed_cache() -> None:
    """Test helper: drop all cached query vectors."""
    global _cache_hits, _cache_misses
    with _cache_lock:
        _embed_cache.clear()
        _cache_hits = 0
        _cache_misses = 0


def embed_cache_stats() -> dict:
    with _cache_lock:
        return {
            "entries": len(_embed_cache),
            "hits": _cache_hits,
            "misses": _cache_misses,
            "enabled": bool(settings.QUERY_EMBED_CACHE_ENABLED),
        }


def _cache_get(text: str) -> list[float] | None:
    if not settings.QUERY_EMBED_CACHE_ENABLED:
        return None
    key = _cache_key(text)
    with _cache_lock:
        vec = _embed_cache.get(key)
        if vec is None:
            return None
        _embed_cache.move_to_end(key)
        global _cache_hits
        _cache_hits += 1
        return list(vec)


def _cache_put(text: str, vector: list[float]) -> None:
    if not settings.QUERY_EMBED_CACHE_ENABLED:
        return
    key = _cache_key(text)
    max_entries = max(1, int(settings.QUERY_EMBED_CACHE_MAX_ENTRIES or 512))
    with _cache_lock:
        _embed_cache[key] = list(vector)
        _embed_cache.move_to_end(key)
        while len(_embed_cache) > max_entries:
            _embed_cache.popitem(last=False)


def embed_texts(
    texts: list[str],
    *,
    usage: UsageAccumulator | None = None,
) -> list[list[float]]:
    """Embed ``texts`` in batches; return vectors in the same order.

    Exact cache (model + dims + text) avoids repeat OpenAI calls for identical
    query strings. Callers must still run fresh retrieval after embedding.
    Retries transient OpenAI errors with exponential backoff.
    """
    global _cache_misses

    if not settings.OPENAI_API_KEY:
        raise ValueError(
            "OPENAI_API_KEY is missing. Set it in the project .env file."
        )

    if not texts:
        return []

    vectors: list[list[float] | None] = [None] * len(texts)
    miss_indices: list[int] = []
    miss_texts: list[str] = []

    for i, text in enumerate(texts):
        cached = _cache_get(text)
        if cached is not None:
            vectors[i] = cached
        else:
            miss_indices.append(i)
            miss_texts.append(text)

    if miss_texts and settings.QUERY_EMBED_CACHE_ENABLED:
        with _cache_lock:
            _cache_misses += len(miss_texts)

    if miss_texts:
        # Large Master Direction PDFs need a longer HTTP timeout than the
        # OpenAI SDK default; keep batches modest to avoid request stalls.
        client = get_openai_client(timeout=300.0)
        batch_size = max(1, min(settings.EMBED_BATCH_SIZE, 16))
        produced: list[list[float]] = []

        for start in range(0, len(miss_texts), batch_size):
            batch = miss_texts[start : start + batch_size]
            batch_vectors = _embed_batch_with_retry(
                client, batch, start_index=start, usage=usage
            )
            produced.extend(batch_vectors)

        if len(produced) != len(miss_texts):
            raise ValueError(
                f"Expected {len(miss_texts)} embedding(s), received {len(produced)}."
            )

        for idx, text, vector in zip(miss_indices, miss_texts, produced, strict=True):
            _cache_put(text, vector)
            vectors[idx] = vector

    out = [v for v in vectors if v is not None]
    if len(out) != len(texts):
        raise ValueError(
            f"Expected {len(texts)} embedding(s), received {len(out)}."
        )
    return out


def _embed_batch_with_retry(
    client,
    batch: list[str],
    *,
    start_index: int,
    usage: UsageAccumulator | None = None,
) -> list[list[float]]:
    delays = [1.0, 2.0, 4.0, 8.0]
    last_error: Exception | None = None

    for attempt, delay in enumerate([0.0, *delays]):
        if delay:
            time.sleep(delay)
        try:
            response = client.embeddings.create(
                model=settings.EMBEDDING_MODEL,
                input=batch,
                dimensions=settings.EMBEDDING_DIMS,
            )
            if len(response.data) != len(batch):
                raise ValueError(
                    f"Expected {len(batch)} embedding(s) in batch starting "
                    f"at {start_index}, received {len(response.data)}."
                )

            ordered = sorted(response.data, key=lambda item: item.index)
            expected = list(range(len(batch)))
            actual = [item.index for item in ordered]
            if actual != expected:
                raise ValueError(
                    f"Unexpected embedding indices for batch at "
                    f"{start_index}: {actual}"
                )

            out: list[list[float]] = []
            for item in ordered:
                vector = list(item.embedding)
                if len(vector) != settings.EMBEDDING_DIMS:
                    raise ValueError(
                        f"Embedding at global index {start_index + item.index} "
                        f"has length {len(vector)}, expected "
                        f"{settings.EMBEDDING_DIMS}."
                    )
                out.append(vector)
            if usage is not None:
                emb_usage = getattr(response, "usage", None)
                tokens = int(getattr(emb_usage, "total_tokens", 0) or 0)
                usage.add_embedding(
                    model=settings.EMBEDDING_MODEL,
                    tokens=tokens or None,
                    texts=len(batch),
                )
            return out

        except RateLimitError as exc:
            last_error = exc
            # Quota / project-budget blocks are not transient — fail immediately.
            # Preserve OpenAI status/type/code/request_id (do not invent a new cause).
            if is_quota_exhausted(exc):
                raise ValueError(
                    format_openai_failure("embeddings.create", exc)
                ) from exc
            continue
        except (APIConnectionError, APITimeoutError) as exc:
            last_error = exc
            continue

    if last_error is not None and isinstance(last_error, RateLimitError):
        raise ValueError(
            format_openai_failure("embeddings.create", last_error)
        ) from last_error
    raise ValueError(
        f"Embedding batch at {start_index} failed after retries: {last_error}"
    )
