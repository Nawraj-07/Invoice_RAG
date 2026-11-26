"""Load and validate Domain Pack JSON from disk (D2)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.domain_intelligence.schemas import (
    Checklist,
    DomainPack,
    DomainTopic,
    EvaluationCase,
    PackMetadata,
)

PACK_MANIFEST = "pack.json"
TOPICS_FILE = "topics.json"
CHECKLISTS_FILE = "checklists.json"
EVALUATIONS_FILE = "evaluations.json"

REQUIRED_FILES = (PACK_MANIFEST, TOPICS_FILE, CHECKLISTS_FILE, EVALUATIONS_FILE)


class DomainPackError(ValueError):
    """Controlled error for pack load / validation failures."""


def default_packs_root() -> Path:
    return Path(__file__).resolve().parent / "packs"


def _safe_pack_dir(packs_root: Path, pack_id: str) -> Path:
    """Resolve pack directory; reject path traversal and unknown ids."""
    root = packs_root.resolve()
    # Only allow simple pack folder names (same rules as domain id).
    if "/" in pack_id or "\\" in pack_id or ".." in pack_id:
        raise DomainPackError(
            f"invalid pack id {pack_id!r}: path separators / traversal not allowed"
        )
    candidate = (root / pack_id).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise DomainPackError(
            f"pack path escapes packs root: {pack_id!r}"
        ) from exc
    if not candidate.is_dir():
        raise DomainPackError(
            f"unknown pack id {pack_id!r}: directory not found under {root}"
        )
    return candidate


def _read_json(path: Path) -> dict | list:
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise DomainPackError(f"missing configuration file: {path}") from exc
    except OSError as exc:
        raise DomainPackError(f"cannot read {path}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DomainPackError(
            f"malformed JSON in {path}: {exc.msg} (line {exc.lineno})"
        ) from exc
    return data


def _as_object(data: dict | list, *, path: Path, key: str | None = None) -> dict:
    if key is None:
        if not isinstance(data, dict):
            raise DomainPackError(f"{path} must contain a JSON object")
        return data
    if not isinstance(data, dict):
        raise DomainPackError(f"{path} must contain a JSON object with key {key!r}")
    if key not in data:
        raise DomainPackError(f"{path} missing required key {key!r}")
    inner = data[key]
    if not isinstance(inner, list):
        raise DomainPackError(f"{path}.{key} must be a JSON array")
    # Return wrapper for callers that expect the list via key
    return data


def load_pack(
    pack_id: str,
    *,
    packs_root: Path | None = None,
) -> DomainPack:
    """Load one pack by id, validate with Pydantic, return DomainPack."""
    root = (packs_root or default_packs_root()).resolve()
    pack_dir = _safe_pack_dir(root, pack_id)

    for name in REQUIRED_FILES:
        if not (pack_dir / name).is_file():
            raise DomainPackError(
                f"pack {pack_id!r} missing required file {name} under {pack_dir}"
            )

    manifest = _as_object(_read_json(pack_dir / PACK_MANIFEST), path=pack_dir / PACK_MANIFEST)
    topics_raw = _as_object(
        _read_json(pack_dir / TOPICS_FILE),
        path=pack_dir / TOPICS_FILE,
        key="topics",
    )
    checklists_raw = _as_object(
        _read_json(pack_dir / CHECKLISTS_FILE),
        path=pack_dir / CHECKLISTS_FILE,
        key="checklists",
    )
    evaluations_raw = _as_object(
        _read_json(pack_dir / EVALUATIONS_FILE),
        path=pack_dir / EVALUATIONS_FILE,
        key="evaluations",
    )

    manifest_id = manifest.get("id")
    if manifest_id != pack_id:
        raise DomainPackError(
            f"pack folder {pack_id!r} does not match pack.json id={manifest_id!r}"
        )

    try:
        topics = [DomainTopic.model_validate(item) for item in topics_raw["topics"]]
        checklists = [
            Checklist.model_validate(item) for item in checklists_raw["checklists"]
        ]
        evaluations = [
            EvaluationCase.model_validate(item)
            for item in evaluations_raw["evaluations"]
        ]
        metadata = PackMetadata.model_validate(manifest.get("metadata") or {})
        pack = DomainPack(
            id=manifest["id"],
            name=manifest["name"],
            description=manifest.get("description") or "",
            version=manifest["version"],
            enabled=bool(manifest.get("enabled", True)),
            topics=topics,
            checklists=checklists,
            evaluations=evaluations,
            metadata=metadata,
        )
    except DomainPackError:
        raise
    except Exception as exc:
        raise DomainPackError(f"pack {pack_id!r} validation failed: {exc}") from exc

    return pack


def list_pack_ids(*, packs_root: Path | None = None) -> list[str]:
    root = (packs_root or default_packs_root()).resolve()
    if not root.is_dir():
        return []
    ids: list[str] = []
    for child in sorted(root.iterdir()):
        if child.is_dir() and not child.name.startswith("."):
            if (child / PACK_MANIFEST).is_file():
                ids.append(child.name)
    return ids


@lru_cache(maxsize=32)
def load_pack_cached(pack_id: str, packs_root: str | None = None) -> DomainPack:
    """Cached load suitable for later request-time use (no Redis)."""
    root = Path(packs_root) if packs_root else default_packs_root()
    return load_pack(pack_id, packs_root=root)


def clear_pack_cache() -> None:
    load_pack_cached.cache_clear()
