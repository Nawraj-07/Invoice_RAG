"""Post-generation legal provision gate (sections / rules).

Blocks invented Act sections that are outside verified ranges or absent from
retrieved context and the local registry. Does not invent new law.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "data" / "legal_registry.json"

# Section / Sec. / s. / धारा  with optional Act cue nearby.
_SECTION_RE = re.compile(
    r"(?P<prefix>"
    r"(?:under\s+)?(?:the\s+)?"
    r"(?P<act>"
    r"cgst(?:\s+act)?|"
    r"sgst(?:\s+act)?|"
    r"igst(?:\s+act)?|"
    r"income[-\s]?tax(?:\s+act)?|"
    r"it\s*act|"
    r"companies\s+act"
    r")?"
    r"[^\n\.]{0,40}?"
    r")"
    r"(?:section|sec\.?|s\.|धारा)\s*"
    r"(?P<num>\d{1,4}[A-Z]{0,3})",
    re.I,
)

_BARE_SECTION_RE = re.compile(
    r"(?:section|sec\.?|s\.|धारा)\s*(?P<num>\d{1,4}[A-Z]{0,3})",
    re.I,
)

_RULE_RE = re.compile(
    r"(?:rule|नियम)\s*(?P<num>\d{1,4}[A-Z]{0,3})",
    re.I,
)


@lru_cache(maxsize=1)
def load_registry() -> dict[str, Any]:
    with _REGISTRY_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)


def extract_section_mentions(text: str) -> list[dict[str, str]]:
    """Return unique section mentions with optional act hint."""
    found: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for match in _SECTION_RE.finditer(text or ""):
        num = match.group("num")
        act = (match.group("act") or "").strip().lower()
        key = (act, num.upper())
        if key in seen:
            continue
        seen.add(key)
        found.append({"act_hint": act, "number": num.upper(), "span": match.group(0)})
    # Bare sections when CGST is clearly in play in the same text.
    if "cgst" in (text or "").lower():
        for match in _BARE_SECTION_RE.finditer(text or ""):
            num = match.group("num").upper()
            key = ("cgst", num)
            if key in seen:
                continue
            # Skip if already captured with richer prefix
            if any(m["number"] == num for m in found):
                continue
            seen.add(key)
            found.append({"act_hint": "cgst", "number": num, "span": match.group(0)})
    return found


def _act_key_from_hint(hint: str) -> str | None:
    h = (hint or "").lower()
    if "cgst" in h or "sgst" in h or "igst" in h:
        return "cgst_act_2017"
    if "income" in h or h.replace(" ", "") in {"itact", "it"}:
        return "income_tax_act_1961"
    return None


def _section_in_chunk_text(number: str, chunk_blob: str) -> bool:
    if not chunk_blob:
        return False
    patterns = [
        rf"\bsection\s*{re.escape(number)}\b",
        rf"\bsec\.?\s*{re.escape(number)}\b",
        rf"\bs\.\s*{re.escape(number)}\b",
        rf"धारा\s*{re.escape(number)}\b",
    ]
    return any(re.search(p, chunk_blob, re.I) for p in patterns)


def _registry_allows_section(act_key: str | None, number: str, registry: dict) -> bool:
    """True if section is a known key or within a declared numeric range."""
    if not act_key:
        return False
    acts = registry.get("acts") or {}
    act = acts.get(act_key) or {}
    known = ((registry.get("known_sections") or {}).get(act_key) or {})
    # Normalize 125A style: check base digits for range; known may be exact.
    if number in known or number.rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ") in known:
        return True
    if number in known:
        return True
    # Try exact then digit stem
    stem = re.match(r"(\d+)", number)
    stem_s = stem.group(1) if stem else number
    if stem_s in known:
        return True
    rng = act.get("section_range")
    if isinstance(rng, dict) and "start" in rng and "end" in rng:
        try:
            n = int(stem_s)
        except ValueError:
            return False
        return int(rng["start"]) <= n <= int(rng["end"])
    return False


def _alias_suggestion(act_key: str | None, number: str, registry: dict) -> dict | None:
    for alias in registry.get("aliases") or []:
        if alias.get("act_key") != act_key:
            continue
        cited = (alias.get("when_user_or_model_cites") or "").lower()
        if number in cited or f"section {number.lower()}" in cited:
            return alias
    # Hard-coded CGST out-of-range helper when alias missing
    if act_key == "cgst_act_2017":
        try:
            n = int(re.match(r"(\d+)", number).group(1))  # type: ignore[union-attr]
        except (AttributeError, ValueError, TypeError):
            return None
        rng = ((registry.get("acts") or {}).get(act_key) or {}).get("section_range") or {}
        end = int(rng.get("end") or 174)
        if n > end:
            return {
                "status": "does_not_exist",
                "suggest_section": "125",
                "suggest_reason": (
                    f"CGST Act sections run 1–{end} only. "
                    "The general penalty is commonly Section 125 "
                    "(confirm current text; needs CA verification)."
                ),
                "needs_ca_verification": True,
            }
    return None


def verify_legal_claims(
    answer: str,
    *,
    retrieved_texts: list[str] | None = None,
    question: str | None = None,
) -> dict[str, Any]:
    """Validate section claims in ``answer``.

    Returns ``{ok, answer, blocked, warnings}``. When blocked claims exist,
    ``answer`` is rewritten to refuse invalid provisions.
    """
    registry = load_registry()
    chunk_blob = "\n".join(retrieved_texts or [])
    combined_hint = f"{question or ''}\n{answer or ''}"
    mentions = extract_section_mentions(combined_hint)
    # Also scan answer alone for bare sections if question implies CGST
    if not mentions:
        mentions = extract_section_mentions(answer or "")

    blocked: list[dict] = []
    allowed: list[dict] = []
    for mention in extract_section_mentions(answer or ""):
        act_key = _act_key_from_hint(mention["act_hint"])
        if not act_key and "cgst" in combined_hint.lower():
            act_key = "cgst_act_2017"
        if not act_key and "income" in combined_hint.lower():
            act_key = "income_tax_act_1961"

        number = mention["number"]
        in_chunks = _section_in_chunk_text(number, chunk_blob)
        in_registry = _registry_allows_section(act_key, number, registry)

        if in_chunks or in_registry:
            allowed.append({**mention, "act_key": act_key, "via": "chunks" if in_chunks else "registry"})
            continue

        # Unknown act + unknown section: block only when clearly asserting CGST/IT
        if act_key is None:
            # Ambiguous "Section 10" etc. — do not hard-block
            allowed.append({**mention, "act_key": None, "via": "ambiguous"})
            continue

        alias = _alias_suggestion(act_key, number, registry)
        blocked.append(
            {
                **mention,
                "act_key": act_key,
                "alias": alias,
            }
        )

    if not blocked:
        return {
            "ok": True,
            "answer": answer,
            "blocked": [],
            "allowed": allowed,
            "warnings": [],
        }

    lines = [
        "I cannot confirm one or more legal provisions mentioned in a draft answer "
        "because they are not present in the retrieved firm documents and are not "
        "validated in the local legal registry."
    ]
    for item in blocked:
        num = item["number"]
        act_key = item.get("act_key")
        act_name = ((registry.get("acts") or {}).get(act_key) or {}).get("name") or act_key
        alias = item.get("alias") or {}
        if alias.get("status") == "does_not_exist":
            lines.append(
                f"- Section {num} under {act_name} does not exist in the registry "
                f"range. {alias.get('suggest_reason') or ''}".strip()
            )
        else:
            suggest = ""
            if alias.get("suggest_section"):
                suggest = (
                    f" Nearest registered provision to consider (needs CA "
                    f"verification): Section {alias['suggest_section']}."
                )
            lines.append(
                f"- Section {num} ({act_name}) was not found in retrieved chunks "
                f"or the verified registry.{suggest}"
            )
    lines.append(
        "Please verify against the official Act text or a CA-reviewed source "
        "before relying on any penalty or threshold figure."
    )
    warnings = [
        f"blocked_section:{b['act_key']}:{b['number']}" for b in blocked
    ]
    return {
        "ok": False,
        "answer": "\n".join(lines),
        "blocked": blocked,
        "allowed": allowed,
        "warnings": warnings,
    }


def apply_legal_verifier(
    answer: str,
    *,
    retrieved_texts: list[str] | None = None,
    question: str | None = None,
    enabled: bool = True,
) -> tuple[str, list[str]]:
    """Return (possibly rewritten answer, warnings)."""
    if not enabled:
        return answer, []
    result = verify_legal_claims(
        answer,
        retrieved_texts=retrieved_texts,
        question=question,
    )
    return result["answer"], list(result.get("warnings") or [])


def threshold_prompt_block() -> str:
    """Short injectable block of registry thresholds for prompts."""
    registry = load_registry()
    lines = [
        "When stating tax-audit or GST reconciliation thresholds, use only "
        "these registry figures and name the Act/year. Mark uncertainty:",
    ]
    for row in registry.get("thresholds") or []:
        lines.append(
            f"- {row.get('label')}: {row.get('figure')} — {row.get('condition')} "
            f"(source: {row.get('source')}; year: {row.get('applicable_year')}; "
            f"needs_ca_verification={row.get('needs_ca_verification')})"
        )
    return "\n".join(lines)
