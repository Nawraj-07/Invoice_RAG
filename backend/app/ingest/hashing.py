
import hashlib
from dataclasses import dataclass
from pathlib import Path


HASH_MAX_BYTES = 50 * 1024 * 1024  # 50 MB
READ_CHUNK_BYTES = 1024 * 1024     # 1 MB


@dataclass(frozen=True)
class FileHash:
    content_hash: str | None
    hash_skipped_reason: str | None


def hash_file(path: Path, max_bytes: int = HASH_MAX_BYTES) -> FileHash:
    try:
        size = path.stat().st_size

    except OSError:
        return FileHash(
            content_hash=None,
            hash_skipped_reason="unreadable",
        )

    if size > max_bytes:
        return FileHash(
            content_hash=None,
            hash_skipped_reason="over_size",
        )

    digest = hashlib.sha256()

    try:
        with path.open("rb") as handle:
            while True:
                block = handle.read(READ_CHUNK_BYTES)

                if not block:
                    break

                digest.update(block)

    except OSError:
        return FileHash(
            content_hash=None,
            hash_skipped_reason="unreadable",
        )

    return FileHash(
        content_hash=digest.hexdigest(),
        hash_skipped_reason=None,
    )
