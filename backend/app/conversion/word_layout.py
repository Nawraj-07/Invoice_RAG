"""Coordinate-based word extraction via PyMuPDF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WordBox:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    page_number: int  # 1-based

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2.0


@dataclass
class PageWords:
    page_number: int
    width: float
    height: float
    words: list[WordBox]
    full_text: str


def extract_page_words(path: Path, page_number: int) -> PageWords:
    """Extract words with page coordinates using PyMuPDF."""
    import fitz

    doc = fitz.open(path)
    try:
        page = doc.load_page(page_number - 1)
        rect = page.rect
        raw = page.get_text("words") or []
        words: list[WordBox] = []
        for item in raw:
            if len(item) < 5:
                continue
            x0, y0, x1, y1, text = item[0], item[1], item[2], item[3], item[4]
            t = str(text).strip()
            if not t:
                continue
            words.append(
                WordBox(
                    text=t,
                    x0=float(x0),
                    y0=float(y0),
                    x1=float(x1),
                    y1=float(y1),
                    page_number=page_number,
                )
            )
        full = page.get_text("text") or ""
        return PageWords(
            page_number=page_number,
            width=float(rect.width),
            height=float(rect.height),
            words=words,
            full_text=full,
        )
    finally:
        doc.close()


def cluster_lines(words: list[WordBox], *, y_tolerance: float = 3.5) -> list[list[WordBox]]:
    """Group words into visual lines (top→bottom), words left→right within line."""
    if not words:
        return []
    ordered = sorted(words, key=lambda w: (w.cy, w.x0))
    lines: list[list[WordBox]] = []
    current: list[WordBox] = [ordered[0]]
    current_y = ordered[0].cy
    for w in ordered[1:]:
        if abs(w.cy - current_y) <= y_tolerance:
            current.append(w)
            current_y = (current_y * (len(current) - 1) + w.cy) / len(current)
        else:
            lines.append(sorted(current, key=lambda x: x.x0))
            current = [w]
            current_y = w.cy
    if current:
        lines.append(sorted(current, key=lambda x: x.x0))
    return lines


def join_words_by_gap(
    words: list[WordBox],
    *,
    space_gap: float = 2.0,
) -> str:
    """
    Join words using x-gap: small/overlapping gap → no space (avoid mid-token splits);
    larger gap → single space.
    """
    if not words:
        return ""
    ordered = sorted(words, key=lambda w: w.x0)
    parts: list[str] = [ordered[0].text]
    prev_x1 = ordered[0].x1
    for w in ordered[1:]:
        gap = w.x0 - prev_x1
        if gap <= space_gap:
            parts.append(w.text)
        else:
            parts.append(" ")
            parts.append(w.text)
        prev_x1 = max(prev_x1, w.x1)
    return "".join(parts).strip()


def line_text(line: list[WordBox], *, space_gap: float = 2.0) -> str:
    return join_words_by_gap(line, space_gap=space_gap)
