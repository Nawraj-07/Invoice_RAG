"""Safe retrieval query rewriting / expansion (D6).

No LLM call. Preserves identifiers. Skips greetings and pure calculations.
"""

from __future__ import annotations

import re

from app.core.config import settings

_GREETING_RE = re.compile(
    r"^(hi|hello|hey|thanks|thank you|ok|okay|bye)\b", re.I
)
_CALC_RE = re.compile(
    r"\b(calculate|compute|emi|simple interest|compound interest|"
    r"\d+\s*%\s*of|gst\s+at\s+\d+)\b",
    re.I,
)
_IDENTIFIER_RE = re.compile(
    r"\b("
    r"section\s*\d+[a-z]?(?:\([0-9a-z]+\))?|"
    r"rule\s*\d+[a-z]?|"
    r"gstr[\s-]*\d+[a-z]?|"
    r"44ab|44ad|44ada|139(?:\s*\(\s*6\s*\))?|"
    r"gstin\s*[0-9a-z]{10,15}|"
    r"fy\s*\d{2,4}[-/]\d{2,4}|"
    r"ay\s*\d{2,4}[-/]\d{2,4}|"
    r"\d{2,4}md"
    r")\b",
    re.I,
)

# Bounded concept expansions — not a large dictionary.
_TOPIC_EXPANSIONS: dict[str, list[str]] = {
    "itc": [
        "Input Tax Credit",
        "Section 16 CGST",
        "GSTR-2B",
        "Rule 36",
        "Rule 37",
    ],
    "gstr1": ["GSTR-1 outward supplies", "B2B invoice reporting"],
    "gstr3b": ["GSTR-3B", "GST return"],
    "tax_invoice": ["Rule 46 tax invoice", "GSTIN HSN"],
    "brs": [
        "bank reconciliation statement",
        "outstanding cheques",
        "deposits in transit",
    ],
    "banking_audit": ["bank audit", "suspense", "BRS"],
    "tax_audit": ["section 44AB tax audit"],
    "first_auditor": ["first statutory auditor", "section 139(6)"],
    "depreciation": ["straight line method", "WDV depreciation"],
    "working_capital": ["current assets", "current liabilities"],
    "tds": ["tax deducted at source", "TDS"],
    "audit_evidence": ["sufficient appropriate audit evidence"],
    "audit_assertions": ["completeness existence valuation"],
}


def should_rewrite(question: str) -> bool:
    q = (question or "").strip()
    if not q or not settings.QUERY_REWRITE_ENABLED:
        return False
    if _GREETING_RE.match(q) and len(q.split()) <= 4:
        return False
    if _CALC_RE.search(q) and len(q.split()) <= 16:
        # Pure calc inputs: keep original for retrieval if any
        return False
    return True


def extract_preserved_identifiers(question: str) -> list[str]:
    return [m.group(0) for m in _IDENTIFIER_RE.finditer(question or "")]


def expand_retrieval_query(
    question: str,
    *,
    embed_query: str | None = None,
    domain_search_terms: list[str] | None = None,
    topic_id: str | None = None,
) -> dict:
    """Build retrieval query variants without changing user meaning.

    Returns dict with original, embed_query, rewritten, expansions_used, skipped_reason.
    """
    original = (question or "").strip()
    base = (embed_query or original).strip() or original
    if not should_rewrite(original):
        return {
            "original": original,
            "embed_query": base,
            "rewritten": base,
            "expansions_used": [],
            "identifiers": extract_preserved_identifiers(original),
            "skipped_reason": "rewrite_disabled_or_greeting_or_calc",
        }

    expansions: list[str] = []
    max_terms = int(settings.QUERY_REWRITE_MAX_TERMS)

    if topic_id and topic_id in _TOPIC_EXPANSIONS:
        for term in _TOPIC_EXPANSIONS[topic_id]:
            if term.lower() not in base.lower() and term not in expansions:
                expansions.append(term)
            if len(expansions) >= max_terms:
                break

    for term in domain_search_terms or []:
        t = (term or "").strip()
        if not t:
            continue
        if t.lower() in base.lower() or t in expansions:
            continue
        expansions.append(t)
        if len(expansions) >= max_terms:
            break

    # Always keep identifiers from the original question.
    ids = extract_preserved_identifiers(original)
    for ident in ids:
        if ident not in expansions and ident.lower() not in base.lower():
            expansions.append(ident)

    rewritten = base
    if expansions:
        # Bounded append — do not replace the base query.
        rewritten = f"{base} {' '.join(expansions[:max_terms])}".strip()

    return {
        "original": original,
        "embed_query": base,
        "rewritten": rewritten,
        "expansions_used": expansions[:max_terms],
        "identifiers": ids,
        "skipped_reason": None,
    }
