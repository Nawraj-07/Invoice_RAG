"""OpenAI embedding helper with batching and retries."""

from __future__ import annotations

import time

from openai import RateLimitError, APIConnectionError, APITimeoutError

from app.chat.tokens import UsageAccumulator
from app.core.config import settings
from app.core.openai_client import get_openai_client
from app.core.openai_errors import format_openai_failure, is_quota_exhausted


def embed_texts(
    texts: list[str],
    *,
    usage: UsageAccumulator | None = None,
) -> list[list[float]]:
    """Embed ``texts`` in batches; return vectors in the same order.

    Retries transient OpenAI errors with exponential backoff.
    """
    if not settings.OPENAI_API_KEY:
        raise ValueError(
            "OPENAI_API_KEY is missing. Set it in the project .env file."
        )

    if not texts:
        return []

    # Large Master Direction PDFs need a longer HTTP timeout than the
    # OpenAI SDK default; keep batches modest to avoid request stalls.
    client = get_openai_client(timeout=300.0)
    batch_size = max(1, min(settings.EMBED_BATCH_SIZE, 16))
    vectors: list[list[float]] = []

    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        batch_vectors = _embed_batch_with_retry(
            client, batch, start_index=start, usage=usage
        )
        vectors.extend(batch_vectors)

    if len(vectors) != len(texts):
        raise ValueError(
            f"Expected {len(texts)} embedding(s), received {len(vectors)}."
        )

    return vectors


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
