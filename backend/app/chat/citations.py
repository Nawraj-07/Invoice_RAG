"""Claim-level citation parsing and page validation (R2-5)."""

from __future__ import annotations

import re

_CITATION_RE = re.compile(
    r"\((?P<path>[^()]+\.pdf)\s*,\s*p\.?\s*(?P<page>\d+)\)",
    re.I,
)
_BULLET_RE = re.compile(r"(?m)^(\s*[-*•]\s+.+)$")


def validate_claim_citations(
    answer: str,
    hits: list[dict],
    *,
    enabled: bool = True,
) -> tuple[str, list[str]]:
    """Drop bullets whose citations are missing or not in ``hits``.

    Returns (cleaned_answer, warnings).
    """
    if not enabled or not answer:
        return answer, []

    allowed: set[tuple[str, int]] = set()
    for hit in hits:
        path = str(hit.get("relative_path") or "").replace("\\", "/").lower()
        page = hit.get("page_number")
        if path and page is not None:
            allowed.add((path, int(page)))
            allowed.add((path.rsplit("/", 1)[-1], int(page)))

    warnings: list[str] = []
    lines_out: list[str] = []
    for line in answer.splitlines():
        if not _BULLET_RE.match(line):
            lines_out.append(line)
            continue
        cites = list(_CITATION_RE.finditer(line))
        if not cites:
            # Require citation on bullets when flag on — drop unsupported.
            warnings.append("dropped_uncited_bullet")
            continue
        ok = True
        for cite in cites:
            path = cite.group("path").replace("\\", "/").lower().strip()
            page = int(cite.group("page"))
            base = path.rsplit("/", 1)[-1]
            if (path, page) not in allowed and (base, page) not in allowed:
                ok = False
                warnings.append(f"bad_citation:{base}:p{page}")
                break
        if ok:
            lines_out.append(line)

    cleaned = "\n".join(lines_out).strip()
    if not cleaned:
        cleaned = (
            "I could not verify claim-level citations against the retrieved "
            "chunks. Please rephrase or ask for a specific document."
        )
        warnings.append("all_claims_dropped")
    return cleaned, warnings


def citation_prompt_addon() -> str:
    return (
        " For every bullet/claim, append a citation exactly like "
        "(relative_path.pdf, p.N) using ONLY paths and page numbers that "
        "appear in the provided context. Do not invent pages. "
        "If you cannot cite a claim, omit that claim."
    )
