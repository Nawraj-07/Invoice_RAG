"""Claim-level citation parsing and page validation (R2-5 / R3 soften)."""

from __future__ import annotations

import re

_CITATION_RE = re.compile(
    r"\((?P<path>[^()]+\.pdf)\s*,\s*p\.?\s*(?P<page>\d+)\)",
    re.I,
)
_SOURCE_LINE_RE = re.compile(
    r"(?i)\*\*?source\*?\*?\s*:\s*(?P<body>.+)$"
)
_BULLET_RE = re.compile(r"(?m)^(\s*[-*•]\s+.+)$")


def _allowed_pairs(hits: list[dict]) -> set[tuple[str, int]]:
    allowed: set[tuple[str, int]] = set()
    for hit in hits:
        path = str(hit.get("relative_path") or "").replace("\\", "/").lower()
        page = hit.get("page_number")
        if path and page is not None:
            allowed.add((path, int(page)))
            allowed.add((path.rsplit("/", 1)[-1], int(page)))
    return allowed


def allowed_path_basenames(hits: list[dict]) -> set[str]:
    out: set[str] = set()
    for hit in hits:
        path = str(hit.get("relative_path") or "").replace("\\", "/").lower()
        if path:
            out.add(path)
            out.add(path.rsplit("/", 1)[-1])
    return out


def extract_cited_pairs(answer: str) -> list[tuple[str, int]]:
    pairs: list[tuple[str, int]] = []
    for cite in _CITATION_RE.finditer(answer or ""):
        path = cite.group("path").replace("\\", "/").lower().strip()
        pairs.append((path, int(cite.group("page"))))
    return pairs


def validate_claim_citations(
    answer: str,
    hits: list[dict],
    *,
    enabled: bool = True,
    drop_uncited_bullets: bool = False,
) -> tuple[str, list[str], bool]:
    """Validate citations against retrieved hits.

    Round 3 behaviour (default):
    - Drop bullets that cite a page/path NOT in hits.
    - Keep uncited bullets (do not hollow out the answer).
    - Return firm_claims_supported=True only if at least one valid citation
      remains OR (when no bullets) the prose is non-empty and hits exist.

    Returns (cleaned_answer, warnings, firm_claims_supported).
    """
    if not enabled or not answer:
        return answer, [], False

    allowed = _allowed_pairs(hits)
    warnings: list[str] = []
    lines_out: list[str] = []
    valid_cite_count = 0

    for line in (answer or "").splitlines():
        if not _BULLET_RE.match(line):
            # Still scrub invalid inline citations in prose lines.
            cleaned_line, n_ok, n_bad = _scrub_line_citations(line, allowed)
            valid_cite_count += n_ok
            if n_bad:
                warnings.append(f"scrubbed_bad_citations:{n_bad}")
            lines_out.append(cleaned_line)
            continue

        cites = list(_CITATION_RE.finditer(line))
        if not cites:
            if drop_uncited_bullets:
                warnings.append("dropped_uncited_bullet")
                continue
            warnings.append("uncited_bullet_kept")
            lines_out.append(line)
            continue

        ok_cites = []
        bad = False
        for cite in cites:
            path = cite.group("path").replace("\\", "/").lower().strip()
            page = int(cite.group("page"))
            base = path.rsplit("/", 1)[-1]
            if (path, page) in allowed or (base, page) in allowed:
                ok_cites.append(cite)
                valid_cite_count += 1
            else:
                bad = True
                warnings.append(f"bad_citation:{base}:p{page}")
        if bad and not ok_cites:
            # Entire bullet rests on invalid citation — drop it.
            warnings.append("dropped_invalid_cited_bullet")
            continue
        if bad and ok_cites:
            # Keep bullet text but remove bad citation spans.
            cleaned = line
            for cite in cites:
                path = cite.group("path").replace("\\", "/").lower().strip()
                page = int(cite.group("page"))
                base = path.rsplit("/", 1)[-1]
                if (path, page) not in allowed and (base, page) not in allowed:
                    cleaned = cleaned.replace(cite.group(0), "").rstrip()
            lines_out.append(cleaned)
        else:
            lines_out.append(line)

    cleaned = "\n".join(lines_out).strip()
    supported = valid_cite_count > 0
    if not cleaned:
        cleaned = (
            "I could not verify claim-level citations against the retrieved "
            "chunks. The available firm documents do not establish a reliable "
            "answer to this question."
        )
        warnings.append("all_claims_dropped")
        supported = False
    return cleaned, warnings, supported


def _scrub_line_citations(
    line: str, allowed: set[tuple[str, int]]
) -> tuple[str, int, int]:
    ok = bad = 0
    out = line
    for cite in list(_CITATION_RE.finditer(line)):
        path = cite.group("path").replace("\\", "/").lower().strip()
        page = int(cite.group("page"))
        base = path.rsplit("/", 1)[-1]
        if (path, page) in allowed or (base, page) in allowed:
            ok += 1
        else:
            bad += 1
            out = out.replace(cite.group(0), "")
    return out, ok, bad


def sources_from_answer_and_hits(answer: str, hits: list[dict]) -> list[dict]:
    """Build sources list from citations actually present in the answer."""
    cited = extract_cited_pairs(answer)
    if not cited:
        # Fall back to hit metadata only when answer has a Source footer path.
        paths_in_answer = {
            p.replace("\\", "/").lower()
            for p in re.findall(r"[\w./\\-]+\.pdf", answer or "", flags=re.I)
        }
        out = []
        seen = set()
        for hit in hits:
            path = str(hit.get("relative_path") or "").replace("\\", "/")
            base = path.rsplit("/", 1)[-1].lower()
            if path.lower() in paths_in_answer or base in paths_in_answer:
                key = (path, hit.get("page_number"))
                if key in seen:
                    continue
                seen.add(key)
                out.append(
                    {
                        "document_id": hit.get("document_id"),
                        "relative_path": hit.get("relative_path"),
                        "page_number": hit.get("page_number"),
                        "chunk_id": hit.get("chunk_id"),
                        "score": hit.get("score"),
                    }
                )
        return out

    out = []
    seen = set()
    for path, page in cited:
        base = path.rsplit("/", 1)[-1]
        for hit in hits:
            hpath = str(hit.get("relative_path") or "").replace("\\", "/").lower()
            hbase = hpath.rsplit("/", 1)[-1]
            if int(hit.get("page_number") or -1) != page:
                continue
            if hpath != path and hbase != base:
                continue
            key = (hpath, page)
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "document_id": hit.get("document_id"),
                    "relative_path": hit.get("relative_path"),
                    "page_number": hit.get("page_number"),
                    "chunk_id": hit.get("chunk_id"),
                    "score": hit.get("score"),
                }
            )
            break
    return out


def citation_prompt_addon() -> str:
    return (
        " For every factual firm-document claim, append a citation exactly like "
        "(relative_path.pdf, p.N) using ONLY paths and page numbers that "
        "appear in the provided context. Prefer inline "
        "**Source:** filename, page N. "
        "Do not invent pages. Do not cite a document for a claim it does not "
        "support. Never leave empty headings or empty bullet points. "
        "If a sub-question cannot be supported, say so explicitly under that "
        "sub-question instead of omitting it."
    )
