"""Reconstruct table grids from OCR word coordinates."""

from __future__ import annotations

from collections import defaultdict

from app.conversion.ocr_service import OcrPageResult, OcrWord
from app.conversion.table_extractor import ExtractedTable


def reconstruct_tables_from_ocr(ocr: OcrPageResult) -> list[ExtractedTable]:
    if not ocr.words:
        return []

    rows_map = _cluster_rows(ocr.words)
    if not rows_map:
        return []

    ordered_ys = sorted(rows_map.keys())
    row_words = [rows_map[y] for y in ordered_ys]
    # Estimate column edges from medians of left positions across rows
    all_lefts = sorted({w.left for row in row_words for w in row})
    col_edges = _cluster_positions(all_lefts, tolerance=25)
    if not col_edges:
        # Single column fallback
        lines = [" ".join(w.text for w in sorted(row, key=lambda x: x.left)) for row in row_words]
        return [
            ExtractedTable(
                page_number=ocr.page_number,
                table_index=0,
                rows=[[ln] for ln in lines],
                engine="ocr_reconstruct",
                warnings=list(ocr.warnings) + ["Reconstructed as single-column text."],
            )
        ]

    grid: list[list[str]] = []
    low_conf = 0
    for row in row_words:
        cells = [""] * len(col_edges)
        for w in sorted(row, key=lambda x: x.left):
            col = _nearest_col(w.left, col_edges)
            if cells[col]:
                cells[col] = f"{cells[col]} {w.text}".strip()
            else:
                cells[col] = w.text
            if w.conf < 60:
                low_conf += 1
        grid.append(cells)

    warnings = list(ocr.warnings)
    if low_conf:
        warnings.append(f"{low_conf} low-confidence OCR tokens on page {ocr.page_number}.")
    if ocr.mean_confidence and ocr.mean_confidence < 60:
        warnings.append("Page marked for review due to OCR quality.")

    return [
        ExtractedTable(
            page_number=ocr.page_number,
            table_index=0,
            rows=grid,
            engine="ocr_reconstruct",
            warnings=warnings,
        )
    ]


def _cluster_rows(words: list[OcrWord], tolerance: int = 12) -> dict[int, list[OcrWord]]:
    buckets: dict[int, list[OcrWord]] = defaultdict(list)
    centers: list[int] = []
    for w in sorted(words, key=lambda x: x.top):
        cy = w.top + w.height // 2
        matched = None
        for c in centers:
            if abs(c - cy) <= tolerance:
                matched = c
                break
        if matched is None:
            centers.append(cy)
            buckets[cy].append(w)
        else:
            buckets[matched].append(w)
    return buckets


def _cluster_positions(values: list[int], tolerance: int = 25) -> list[int]:
    if not values:
        return []
    clusters: list[list[int]] = [[values[0]]]
    for v in values[1:]:
        if abs(v - clusters[-1][-1]) <= tolerance:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    return [sorted(c)[len(c) // 2] for c in clusters]


def _nearest_col(left: int, edges: list[int]) -> int:
    best_i = 0
    best_d = abs(left - edges[0])
    for i, e in enumerate(edges[1:], start=1):
        d = abs(left - e)
        if d < best_d:
            best_d = d
            best_i = i
    return best_i
