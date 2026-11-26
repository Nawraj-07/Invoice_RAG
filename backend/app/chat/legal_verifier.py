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
    """Load local legal registry; empty dict if file missing (never crash chat)."""
    try:
        with _REGISTRY_PATH.open(encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}


def clear_registry_cache() -> None:
    load_registry.cache_clear()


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
    if "companies" in h:
        return "companies_act_2013"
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
                "suggest_section": None,
                "suggest_reason": (
                    f"Local registry lists CGST section numbers 1–{end} only; "
                    "registry range alone is not full authoritative verification. "
                    "Do not assume a general penalty section applies to every "
                    "contravention — identify the alleged breach, period, and any "
                    "specific penalty provision (needs CA / official Act verification)."
                ),
                "needs_ca_verification": True,
            }
    return None


def verify_legal_claims(
    answer: str,
    *,
    retrieved_texts: list[str] | None = None,
    question: str | None = None,
    mode: str = "strict",
) -> dict[str, Any]:
    """Validate section claims in ``answer``.

    ``mode``:
      - ``strict``: block unknown IT/Companies sections (firm answers).
      - ``advisory``: only hard-block clearly invalid CGST out-of-range
        sections; warn on other unverified cites without wiping the answer.

    Returns ``{ok, answer, blocked, warnings}``.
    """
    registry = load_registry()
    chunk_blob = "\n".join(retrieved_texts or [])
    combined_hint = f"{question or ''}\n{answer or ''}"

    blocked: list[dict] = []
    allowed: list[dict] = []
    soft_warnings: list[str] = []
    for mention in extract_section_mentions(answer or ""):
        act_key = _act_key_from_hint(mention["act_hint"])
        if not act_key and "cgst" in combined_hint.lower():
            act_key = "cgst_act_2017"
        if not act_key and "income" in combined_hint.lower():
            act_key = "income_tax_act_1961"
        if not act_key and "companies" in combined_hint.lower():
            act_key = "companies_act_2013"

        number = mention["number"]
        in_chunks = _section_in_chunk_text(number, chunk_blob)
        in_registry = _registry_allows_section(act_key, number, registry)

        if in_chunks or in_registry:
            allowed.append(
                {
                    **mention,
                    "act_key": act_key,
                    "via": "chunks" if in_chunks else "registry",
                }
            )
            continue

        if act_key is None:
            allowed.append({**mention, "act_key": None, "via": "ambiguous"})
            continue

        alias = _alias_suggestion(act_key, number, registry)
        is_hard_invalid = bool(
            alias and alias.get("status") == "does_not_exist"
        ) or (
            act_key == "cgst_act_2017"
            and not in_registry
            and not in_chunks
        )

        # Advisory mode: only hard-block nonexistent CGST sections.
        if mode == "advisory" and not is_hard_invalid:
            soft_warnings.append(
                f"unverified_section:{act_key}:{number}"
            )
            allowed.append(
                {**mention, "act_key": act_key, "via": "advisory_pass"}
            )
            continue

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
            "warnings": soft_warnings,
        }

    # For hard blocks: if advisory/professional content exists, prepend a
    # correction note rather than discarding the entire answer when the only
    # issue is a nonexistent CGST section mixed with useful caveats.
    lines = [
        "Legal verification note:",
    ]
    for item in blocked:
        num = item["number"]
        act_key = item.get("act_key")
        act_name = (
            ((registry.get("acts") or {}).get(act_key) or {}).get("name")
            or act_key
        )
        alias = item.get("alias") or {}
        if alias.get("status") == "does_not_exist":
            lines.append(
                f"- Section {num} under {act_name}: local registry does not "
                f"list this section (registry range is a screening aid only, "
                f"not a substitute for the official Act text). "
                f"{alias.get('suggest_reason') or ''}".strip()
            )
        else:
            lines.append(
                f"- Section {num} ({act_name}) was not confirmed in retrieved "
                f"chunks or the local registry. Authoritative Act text was not "
                f"consulted in this turn (needs CA / official verification)."
            )

    # Prefer correction note; for nonexistent CGST sections do not keep the
    # model's invented explanation of the invalid section.
    hard_nonexistent = any(
        (b.get("alias") or {}).get("status") == "does_not_exist"
        or (
            b.get("act_key") == "cgst_act_2017"
            and not _registry_allows_section(
                "cgst_act_2017", b["number"], registry
            )
        )
        for b in blocked
    )
    # Single non-duplicated closer (do not repeat the same paragraph twice).
    closer = (
        "Authoritative Act text was not fetched here. Before naming any "
        "penalty section, identify the alleged contravention, the period, "
        "and whether a specific penalty provision applies — do not assume "
        "one general penalty covers every case."
    )
    note = "\n".join(lines) + "\n\n" + closer
    if mode == "advisory" and not hard_nonexistent:
        new_answer = note + "\n\n" + (answer or "")
    else:
        new_answer = note
    new_answer = _dedupe_repeated_sentences(new_answer)

    warnings = [
        f"blocked_section:{b['act_key']}:{b['number']}" for b in blocked
    ] + soft_warnings
    return {
        "ok": False,
        "answer": new_answer,
        "blocked": blocked,
        "allowed": allowed,
        "warnings": warnings,
    }


def _dedupe_repeated_sentences(text: str) -> str:
    """Drop consecutive duplicate sentences/paragraphs (Round 4 Q7)."""
    parts = re.split(r"(\n{2,})", text or "")
    out: list[str] = []
    prev_norm = ""
    for part in parts:
        if part.startswith("\n"):
            out.append(part)
            continue
        norm = re.sub(r"\s+", " ", part.strip().lower())
        if norm and norm == prev_norm:
            continue
        # Also drop near-duplicate lines that restate the same closer.
        if prev_norm and norm and (
            norm in prev_norm or prev_norm in norm
        ) and len(norm) > 40:
            continue
        out.append(part)
        if norm:
            prev_norm = norm
    # Collapse duplicate "Do not assume" lines inside a block.
    joined = "".join(out)
    seen_lines: set[str] = set()
    lines_out: list[str] = []
    for line in joined.splitlines():
        key = re.sub(r"\s+", " ", line.strip().lower())
        if key and key in seen_lines and (
            "do not assume" in key or "alleged contravention" in key
        ):
            continue
        if key:
            seen_lines.add(key)
        lines_out.append(line)
    return "\n".join(lines_out).strip()


def apply_legal_verifier(
    answer: str,
    *,
    retrieved_texts: list[str] | None = None,
    question: str | None = None,
    enabled: bool = True,
    mode: str = "strict",
) -> tuple[str, list[str]]:
    """Return (possibly rewritten answer, warnings)."""
    if not enabled:
        return answer, []
    result = verify_legal_claims(
        answer,
        retrieved_texts=retrieved_texts,
        question=question,
        mode=mode,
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
