"""
Read-only inventory scanner for CA_AGENT / Assignment 0.

Usage:
  set DATA_ROOT=D:\\data
  python backend/scripts/inventory_scan.py

Rules:
  - Never writes under DATA_ROOT
  - Never opens Qdrant for write
  - Never executes archives
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


NON_INGESTIBLE_EXT = {".zip", ".exe", ".msi", ".bat", ".cmd", ".ps1", ".dll", ".sys"}
INGESTIBLE_EXT = {".pdf", ".txt", ".docx", ".xlsx", ".pptx", ".json", ".yaml", ".yml", ".md", ".csv"}
HASH_MAX_BYTES = 50 * 1024 * 1024  # 50 MB


def human_bytes(n: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(n)
    for u in units:
        if size < 1024 or u == units[-1]:
            return f"{size:.2f} {u}"
        size /= 1024
    return f"{n} B"


def sha256_file(path: Path, max_bytes: int = HASH_MAX_BYTES) -> str | None:
    try:
        if path.stat().st_size > max_bytes:
            return None
        h = hashlib.sha256()
        with path.open("rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def top_level_bucket(root: Path, path: Path) -> str:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return "(outside)"
    parts = rel.parts
    if len(parts) == 1:
        return "(root_files)"
    return parts[0]


def scan(root: Path) -> dict:
    by_bucket_ext: dict[str, Counter] = defaultdict(Counter)
    by_bucket_bytes: dict[str, int] = defaultdict(int)
    by_bucket_files: dict[str, int] = defaultdict(int)
    ext_global: Counter = Counter()
    bytes_global = 0
    file_count = 0
    dir_count = 0
    largest: list[tuple[int, str]] = []
    non_ingestible: list[tuple[str, int]] = []
    ingestible_count = 0
    unknown_ext: Counter = Counter()
    hash_map: dict[str, list[str]] = defaultdict(list)
    unreadable: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root):
        # skip nothing under data; inventory must see all
        dir_count += len(dirnames)
        for name in filenames:
            full = Path(dirpath) / name
            file_count += 1
            try:
                size = full.stat().st_size
            except OSError as e:
                unreadable.append(f"{full}: {e}")
                continue

            ext = full.suffix.lower() or "(no_ext)"
            bucket = top_level_bucket(root, full)
            by_bucket_ext[bucket][ext] += 1
            by_bucket_bytes[bucket] += size
            by_bucket_files[bucket] += 1
            ext_global[ext] += 1
            bytes_global += size
            largest.append((size, str(full)))

            if ext in NON_INGESTIBLE_EXT:
                non_ingestible.append((str(full), size))
            elif ext in INGESTIBLE_EXT:
                ingestible_count += 1
            else:
                unknown_ext[ext] += 1

            digest = sha256_file(full)
            if digest:
                hash_map[digest].append(str(full))

    largest.sort(reverse=True)
    duplicates = {h: paths for h, paths in hash_map.items() if len(paths) > 1}

    special = {
        "manifests": (root / "manifests").is_dir(),
        "processed": (root / "processed").is_dir(),
        "qdrant_db": (root / "qdrant_db").is_dir(),
        "audit_manifest.yaml": (root / "audit_manifest.yaml").is_file(),
        "processed_chunks.json": (root / "processed" / "processed_chunks.json").is_file(),
    }

    manifest_files = []
    manifests_dir = root / "manifests"
    if manifests_dir.is_dir():
        manifest_files = sorted(str(p) for p in manifests_dir.rglob("*") if p.is_file())

    processed_files = []
    processed_dir = root / "processed"
    if processed_dir.is_dir():
        processed_files = sorted(str(p) for p in processed_dir.rglob("*") if p.is_file())

    qdrant_meta = None
    meta_path = root / "qdrant_db" / "meta.json"
    if meta_path.is_file():
        try:
            qdrant_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            qdrant_meta = {"error": str(e)}

    return {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "data_root": str(root),
        "totals": {
            "files": file_count,
            "dirs_seen_entries": dir_count,
            "bytes": bytes_global,
            "bytes_human": human_bytes(bytes_global),
            "ingestible_files": ingestible_count,
            "non_ingestible_files": len(non_ingestible),
            "unreadable": len(unreadable),
            "hashed_files": sum(len(v) for v in hash_map.values()),
            "duplicate_hash_groups": len(duplicates),
        },
        "extensions_global": dict(ext_global.most_common()),
        "unknown_extensions": dict(unknown_ext.most_common()),
        "by_top_level": {
            bucket: {
                "files": by_bucket_files[bucket],
                "bytes": by_bucket_bytes[bucket],
                "bytes_human": human_bytes(by_bucket_bytes[bucket]),
                "extensions": dict(by_bucket_ext[bucket].most_common()),
            }
            for bucket in sorted(by_bucket_files.keys())
        },
        "top_20_largest": [
            {"path": path, "bytes": size, "bytes_human": human_bytes(size)}
            for size, path in largest[:20]
        ],
        "non_ingestible_sample": [
            {"path": p, "bytes": s, "bytes_human": human_bytes(s)}
            for p, s in sorted(non_ingestible, key=lambda x: -x[1])[:30]
        ],
        "non_ingestible_bytes": sum(s for _, s in non_ingestible),
        "duplicates_sample": [
            {"sha256": h, "count": len(paths), "paths": paths}
            for h, paths in list(duplicates.items())[:20]
        ],
        "special_paths": special,
        "manifest_files": manifest_files,
        "processed_files": processed_files,
        "qdrant_meta": qdrant_meta,
        "unreadable_sample": unreadable[:20],
    }


def print_report(report: dict) -> None:
    t = report["totals"]
    print("=" * 72)
    print("CA_AGENT — DATA INVENTORY (read-only)")
    print("=" * 72)
    print(f"DATA_ROOT:     {report['data_root']}")
    print(f"Scanned at:    {report['scanned_at']}")
    print(f"Total files:   {t['files']}")
    print(f"Total size:    {t['bytes_human']} ({t['bytes']} bytes)")
    print(f"Ingestible:    {t['ingestible_files']}")
    print(f"Non-ingestible:{t['non_ingestible_files']} "
          f"({human_bytes(report['non_ingestible_bytes'])})")
    print(f"Hashed (<=50MB): {t['hashed_files']}")
    print(f"Duplicate groups: {t['duplicate_hash_groups']}")
    print()
    print("--- Top-level folders ---")
    for name, info in report["by_top_level"].items():
        print(f"  {name}: {info['files']} files, {info['bytes_human']}")
        for ext, count in list(info["extensions"].items())[:8]:
            print(f"      {ext}: {count}")
    print()
    print("--- Global extensions ---")
    for ext, count in list(report["extensions_global"].items())[:15]:
        print(f"  {ext}: {count}")
    print()
    print("--- Top 20 largest files ---")
    for i, row in enumerate(report["top_20_largest"], 1):
        print(f"  {i:2d}. {row['bytes_human']:>10}  {row['path']}")
    print()
    print("--- Special paths ---")
    for k, v in report["special_paths"].items():
        print(f"  {k}: {v}")
    if report["manifest_files"]:
        print("  manifest files:")
        for p in report["manifest_files"]:
            print(f"    - {p}")
    if report["processed_files"]:
        print("  processed files:")
        for p in report["processed_files"]:
            print(f"    - {p}")
    if report.get("qdrant_meta"):
        print("--- Qdrant meta.json (read-only) ---")
        print(json.dumps(report["qdrant_meta"], indent=2)[:2000])
    print("=" * 72)


def main() -> int:
    root = Path(os.environ.get("DATA_ROOT", r"D:\data")).expanduser()
    if not root.is_dir():
        print(f"ERROR: DATA_ROOT is not a directory: {root}", file=sys.stderr)
        return 1

    print(f"Scanning (read-only): {root}", flush=True)
    report = scan(root)
    print_report(report)

    # Write JSON report into the *repo*, never into DATA_ROOT
    out_dir = Path(__file__).resolve().parents[2] / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "inventory_scan_raw.json"
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nWrote machine-readable report: {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
