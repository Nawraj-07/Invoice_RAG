"""Post-generation answer quality checks (Round 3)."""

from __future__ import annotations

import re

_HEADING_RE = re.compile(r"(?m)^(#{1,6}\s+\S.*|\*\*[^*\n]+\*\*\s*:?\s*)$")
_EMPTY_BULLET_RE = re.compile(r"(?m)^\s*[-*•]\s*$")
_SOURCE_FOOTER_RE = re.compile(
    r"(?is)(?:\*\*)?sources?(?:\*\*)?\s*:?\s*(.*)$"
)


def has_empty_headings(answer: str) -> bool:
    """True when a markdown heading is followed only by blank/another heading."""
    lines = (answer or "").splitlines()
    for i, line in enumerate(lines):
        if not _HEADING_RE.match(line.strip()):
            continue
        # Look ahead for non-empty non-heading content
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j >= len(lines):
            return True
        if _HEADING_RE.match(lines[j].strip()):
            return True
    return False


def has_empty_bullets(answer: str) -> bool:
    return bool(_EMPTY_BULLET_RE.search(answer or ""))


def is_thin_or_header_only(answer: str) -> bool:
    """Detect answers that are mostly headings/Sources with little body."""
    text = (answer or "").strip()
    if not text:
        return True
    # Strip source footer for body measurement
    body = _SOURCE_FOOTER_RE.sub("", text).strip()
    body_no_head = "\n".join(
        ln for ln in body.splitlines() if not _HEADING_RE.match(ln.strip())
    ).strip()
    # Fewer than ~40 content chars after removing headings → thin
    compact = re.sub(r"\s+", " ", body_no_head)
    if len(compact) < 40:
        return True
    if has_empty_headings(text) or has_empty_bullets(text):
        return True
    return False


def strip_invalid_source_footer(answer: str, allowed_paths: set[str]) -> str:
    """Remove .pdf names in a trailing Sources: line that were not retrieved."""
    m = _SOURCE_FOOTER_RE.search(answer or "")
    if not m:
        return answer
    footer = m.group(1) or ""
    kept: list[str] = []
    for token in re.findall(r"[\w./\\-]+\.pdf", footer, flags=re.I):
        norm = token.replace("\\", "/").lower()
        base = norm.rsplit("/", 1)[-1]
        if norm in allowed_paths or base in allowed_paths:
            kept.append(token)
    head = (answer or "")[: m.start()].rstrip()
    if not kept:
        return head
    return head + "\n\n**Source:** " + "; ".join(kept)


def dedupe_source_banners(answer: str) -> str:
    """Collapse repeated **General Knowledge** / Sources headers."""
    text = answer or ""
    # Keep first GK banner; drop immediate repeats.
    gk = re.compile(
        r"(?is)(\*\*general knowledge\*\*[^\n]*\n+)(?:\s*\*\*general knowledge\*\*[^\n]*\n+)+"
    )
    text = gk.sub(r"\1", text)
    return text


def completeness_issues(
    answer: str,
    *,
    question: str = "",
    source_label: str = "",
    firm_claims_supported: bool = False,
) -> list[str]:
    """Return human-readable completeness problems (empty if OK)."""
    issues: list[str] = []
    text = (answer or "").strip()
    if not text:
        issues.append("empty_answer")
        return issues
    if is_thin_or_header_only(text):
        issues.append("thin_or_empty_structure")
    if has_empty_headings(text):
        issues.append("empty_headings")
    if has_empty_bullets(text):
        issues.append("empty_bullets")
    lower = text.lower()
    # Source classification consistency cues in body for GK/professional.
    if source_label == "general_knowledge" and not any(
        m in lower
        for m in (
            "general knowledge",
            "not from firm",
            "not firm-document",
            "model knowledge",
            "trained knowledge",
        )
    ):
        # Soft: do not fail hard — callers may prepend banner.
        issues.append("missing_gk_label_hint")
    if source_label == "firm_documents" and not firm_claims_supported:
        issues.append("firm_label_without_support")
    # Question coverage heuristic: if question asks multiple parts (and/or),
    # require a reasonably long answer.
    q = (question or "").lower()
    if (" and " in q or ";" in q) and len(re.sub(r"\s+", " ", text)) < 120:
        issues.append("possibly_incomplete_multipart")
    return issues


def classify_source_label(
    *,
    route_source: str,
    grounded: bool,
    answer: str,
    has_firm_hits: bool,
    has_web: bool,
    firm_claims_supported: bool,
) -> tuple[str, bool]:
    """Return (answer_source, grounded) with Round-3 classification rules.

    Categories (API values, backward compatible):
    - firm_documents
    - general_knowledge
    - web (CURRENT_EXTERNAL_SOURCE)
    - mixed
    - insufficient_evidence
    - calculated / conversational unchanged
    """
    src = route_source or "general_knowledge"
    if src in {"calculated", "conversational"}:
        return src, False

    lower = (answer or "").lower()
    refusalish = any(
        p in lower
        for p in (
            "do not know from the indexed",
            "indexed firm documents mein",
            "अनुक्रमित फर्म",
            "insufficient",
            "could not verify",
            "not establish",
            "no sufficiently relevant",
        )
    )

    if src == "insufficient_evidence" or (refusalish and not firm_claims_supported):
        return "insufficient_evidence", False

    if src == "firm_documents":
        if not has_firm_hits or not firm_claims_supported:
            return "insufficient_evidence", False
        # Mixed markers: answer explicitly separates general knowledge
        if "**general knowledge**" in lower or "not from firm documents" in lower:
            return "mixed", False
        return "firm_documents", True

    if src == "hybrid":
        if has_firm_hits and firm_claims_supported and has_web:
            return "mixed", False
        if has_firm_hits and firm_claims_supported:
            return "firm_documents", True
        if has_web:
            return "web", False
        return "insufficient_evidence", False

    if src in {"web", "web_search"}:
        return "web", False

    # professional / general
    return "general_knowledge", False
