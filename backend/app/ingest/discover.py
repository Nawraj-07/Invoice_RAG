
import stat
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.ingest.constants import (
    ALLOWED_EXTENSIONS,
    DENIED_EXTENSIONS,
    SKIPPED_DIRECTORIES,
)
from app.ingest.hashing import hash_file


@dataclass(frozen=True)
class DiscoveredFile:
    relative_path: str
    size_bytes: int
    extension: str
    classification: str
    content_hash: str | None
    hash_skipped_reason: str | None


def discover_files(
    root: Path | None = None,
    limit: int | None = None,
) -> list[DiscoveredFile]:

    data_root = Path(root) if root is not None else Path(settings.DATA_ROOT)

    if limit is not None and limit <= 0:
        return []

    discovered: list[DiscoveredFile] = []
    allowed_count = 0

    for path in data_root.rglob("*"):

        relative_path = path.relative_to(data_root).as_posix()
        extension = path.suffix.lower()

        try:
            file_stat = path.stat()

            if not stat.S_ISREG(file_stat.st_mode):
                continue

            size_bytes = file_stat.st_size

        except OSError:
            discovered.append(
                DiscoveredFile(
                    relative_path=relative_path,
                    size_bytes=0,
                    extension=extension,
                    classification="skip",
                    content_hash=None,
                    hash_skipped_reason=None,
                )
            )
            continue

        folder_parts = relative_path.split("/")[:-1]

        if any(
            folder.lower() in SKIPPED_DIRECTORIES
            for folder in folder_parts
        ):
            classification = "skip"
            content_hash = None
            hash_skipped_reason = None

        elif extension in DENIED_EXTENSIONS:
            classification = "deny"
            content_hash = None
            hash_skipped_reason = None

        elif extension in ALLOWED_EXTENSIONS:
            classification = "allow"

            file_hash = hash_file(path)

            content_hash = file_hash.content_hash
            hash_skipped_reason = file_hash.hash_skipped_reason

        else:
            classification = "skip"
            content_hash = None
            hash_skipped_reason = None

        discovered.append(
            DiscoveredFile(
                relative_path=relative_path,
                size_bytes=size_bytes,
                extension=extension,
                classification=classification,
                content_hash=content_hash,
                hash_skipped_reason=hash_skipped_reason,
            )
        )

        if classification == "allow":
            allowed_count += 1

            if limit is not None and allowed_count >= limit:
                break

    return discovered
