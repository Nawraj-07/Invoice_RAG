"""P3-F: safe clarification for ambiguous legal references.

Stops retrieval/answer generation when a bare Section/Rule/Form reference
cannot be bound to a single Act grounded in the current question or history.
Does not invent Acts or statutory provisions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.chat.language import detect_language

ResolutionStatus = Literal["resolved", "ambiguous", "insufficient", "not_applicable"]

# Bare statutory refs (EN / Hinglish / Hindi धारा).
_BARE_SECTION_RE = re.compile(
    r"(?:"
    r"\b(?:section|sec\.?|u/s)\s*(?P<section>\d+[a-z0-9().]*)\b"
    r"|धारा\s*(?P<section_hi>\d+[a-z0-9().]*)"
    r")",
    re.I,
)
_BARE_RULE_RE = re.compile(r"\brule\s*(?P<rule>\d+[a-z0-9().]*)\b", re.I)
_BARE_FORM_RE = re.compile(r"\bform\s*(?P<form>\d+[a-z]*)\b", re.I)

# Explicit Act / law cues in the *current* question → no clarification.
_EXPLICIT_ACT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "CGST Act",
        re.compile(
            r"\b(cgst(\s+act)?|gst\s+act|gst\s+wale|under\s+gst|of\s+(the\s+)?gst)\b",
            re.I,
        ),
    ),
    (
        "IGST Act",
        re.compile(r"\bigst(\s+act)?\b", re.I),
    ),
    (
        "SGST Act",
        re.compile(r"\bsgst(\s+act)?\b", re.I),
    ),
    (
        "Income Tax Act",
        re.compile(
            r"\b(income[\s-]?tax(\s+act)?|it\s+act|आयकर|"
            r"tax\s+audit|44ab|44ad|44ada)\b",
            re.I,
        ),
    ),
    (
        "Companies Act",
        re.compile(
            r"\b(companies\s+act|section\s*139|first\s+statutory\s+auditor|"
            r"statutory\s+auditor)\b",
            re.I,
        ),
    ),
]

# History grounding templates — `{num}` is replaced with the section id.
_HISTORY_ACT_NEAR_SECTION: list[tuple[str, str]] = [
    (
        "CGST Act",
        r"(?:cgst|gst|itc).{0,40}section\s*{num}\b"
        r"|\bsection\s*{num}\b.{0,40}(?:cgst|gst|itc|input\s+tax)",
    ),
    (
        "Income Tax Act",
        r"(?:income[\s-]?tax|it\s+act).{0,40}section\s*{num}\b"
        r"|\bsection\s*{num}\b.{0,40}(?:income[\s-]?tax|it\s+act)",
    ),
    (
        "Companies Act",
        r"(?:companies\s+act).{0,40}section\s*{num}\b"
        r"|\bsection\s*{num}\b.{0,40}(?:companies\s+act|auditor)",
    ),
]

_DOMAIN_CUES: list[tuple[str, re.Pattern[str], str]] = [
    # (domain_key, pattern, display_label_if_topic_only)
    ("gst", re.compile(r"\b(gst|cgst|sgst|igst|itc|gstr)\b", re.I), "GST / CGST"),
    (
        "income_tax",
        re.compile(r"\b(income[\s-]?tax|tds|form\s*\d+|traces|44ab)\b", re.I),
        "Income Tax",
    ),
    (
        "companies",
        re.compile(r"\b(companies\s+act|section\s*139|statutory\s+auditor)\b", re.I),
        "Companies Act",
    ),
]

_SKIP_ROUTES = frozenset({"conversational", "calculation", "writing"})


@dataclass(frozen=True)
class LegalRefResolution:
    """Structured clarification / resolution result for a legal reference."""

    status: ResolutionStatus
    ref_kind: str | None = None  # section | rule | form
    ref_id: str | None = None
    resolved_act: str | None = None
    candidate_acts: tuple[str, ...] = ()
    message: str | None = None
    reason: str = ""
    original_question: str = ""

    def requires_clarification(self) -> bool:
        return self.status in {"ambiguous", "insufficient"}

    def to_api_dict(self) -> dict:
        return {
            "status": self.status,
            "ref_kind": self.ref_kind,
            "ref_id": self.ref_id,
            "resolved_act": self.resolved_act,
            "candidate_acts": list(self.candidate_acts),
            "reason": self.reason,
            "requires_clarification": self.requires_clarification(),
        }


def _normalize_id(raw: str | None) -> str | None:
    if not raw:
        return None
    return re.sub(r"\s+", "", raw.strip().lower())


def _extract_bare_ref(question: str) -> tuple[str, str] | None:
    """Return (kind, id) for the primary bare legal ref, if any."""
    q = question or ""
    # Prefer section (most ambiguous across Acts).
    m = _BARE_SECTION_RE.search(q)
    if m:
        rid = _normalize_id(m.group("section") or m.group("section_hi"))
        if rid:
            return "section", rid
    m = _BARE_RULE_RE.search(q)
    if m:
        rid = _normalize_id(m.group("rule"))
        if rid:
            return "rule", rid
    m = _BARE_FORM_RE.search(q)
    if m:
        rid = _normalize_id(m.group("form"))
        if rid:
            return "form", rid
    return None


def _explicit_acts_in_text(text: str) -> list[str]:
    found: list[str] = []
    for label, pat in _EXPLICIT_ACT_PATTERNS:
        if pat.search(text or ""):
            if label not in found:
                found.append(label)
    return found


def _history_section_acts(history: list[dict] | None, section_id: str) -> list[str]:
    """Acts grounded by co-mention of the same section id in history."""
    acts: list[str] = []
    sid = re.escape(section_id)
    for item in history or []:
        content = (item.get("content") or "").strip()
        if not content:
            continue
        for label, tmpl in _HISTORY_ACT_NEAR_SECTION:
            pat = re.compile(tmpl.replace("{num}", sid), re.I)
            if pat.search(content) and label not in acts:
                acts.append(label)
        # Direct "CGST Section 16" / "Section 16 of the CGST Act"
        if re.search(
            rf"\bcgst\b.{{0,20}}section\s*{sid}\b|\bsection\s*{sid}\b.{{0,30}}cgst",
            content,
            re.I,
        ):
            if "CGST Act" not in acts:
                acts.append("CGST Act")
    return acts


def _history_domains(history: list[dict] | None) -> list[tuple[str, str]]:
    """Ordered unique (domain_key, display_label) grounded in history text."""
    seen: list[tuple[str, str]] = []
    keys: set[str] = set()
    for item in history or []:
        content = (item.get("content") or "").strip()
        if not content:
            continue
        for key, pat, label in _DOMAIN_CUES:
            if key in keys:
                continue
            if pat.search(content):
                keys.add(key)
                seen.append((key, label))
    return seen


def _form_ids_in_history(history: list[dict] | None) -> set[str]:
    ids: set[str] = set()
    for item in history or []:
        for m in _BARE_FORM_RE.finditer(item.get("content") or ""):
            fid = _normalize_id(m.group("form"))
            if fid:
                ids.add(fid)
    return ids


def _section_ids_in_history(history: list[dict] | None) -> set[str]:
    ids: set[str] = set()
    for item in history or []:
        for m in _BARE_SECTION_RE.finditer(item.get("content") or ""):
            sid = _normalize_id(m.group("section") or m.group("section_hi"))
            if sid:
                ids.add(sid)
    return ids


_DOMAIN_TO_ACT = {
    "gst": "CGST Act",
    "income_tax": "Income Tax Act",
    "companies": "Companies Act",
}


def _build_message(
    *,
    status: ResolutionStatus,
    ref_kind: str,
    ref_id: str,
    candidates: list[str],
    language: str,
    note_form_mismatch: bool = False,
) -> str:
    kind_en = {"section": "Section", "rule": "Rule", "form": "Form"}.get(
        ref_kind, ref_kind.title()
    )
    kind_hi = {"section": "धारा", "rule": "नियम", "form": "फॉर्म"}.get(
        ref_kind, kind_en
    )
    ref_en = f"{kind_en} {ref_id}"
    ref_hi = f"{kind_hi} {ref_id}"

    if language == "hi":
        if status == "ambiguous" and len(candidates) >= 2:
            choices = " या ".join(candidates)
            return (
                f"कृपया स्पष्ट करें: क्या आप {ref_hi} "
                f"({choices}) में से किसके बारे में पूछ रहे हैं?"
            )
        if status == "ambiguous" and candidates:
            return (
                f"कृपया बताएँ कि {ref_hi} किस अधिनियम/कानून की है"
                f" — उदाहरण: {candidates[0]}?"
            )
        base = f"कृपया बताएँ कि {ref_hi} किस अधिनियम या कानून की है?"
        if note_form_mismatch:
            base += (
                f" पिछली बात Form {ref_id} से संबंधित थी,"
                f" जो {ref_hi} से अलग है।"
            )
        return base

    if language == "hinglish":
        if status == "ambiguous" and len(candidates) >= 2:
            choices = " ya ".join(candidates)
            return (
                f"Clarify please: {ref_en} kis Act ka hai — {choices}?"
            )
        if note_form_mismatch:
            return (
                f"{ref_en} kis Act/law ki baat hai? Pehle Form {ref_id} "
                f"discuss hua tha — woh {ref_en} nahi hai."
            )
        if candidates:
            return (
                f"{ref_en} kis Act ka hai — {candidates[0]} ya koi aur Act?"
            )
        return f"{ref_en} kis Act ya law ki baat hai? Thoda clear karein."

    # English
    if status == "ambiguous" and len(candidates) >= 2:
        if len(candidates) == 2:
            return (
                f"Do you mean {ref_en} of the {candidates[0]} "
                f"or {ref_en} of the {candidates[1]}?"
            )
        joined = ", ".join(candidates[:-1]) + f", or {candidates[-1]}"
        return f"Which law does {ref_en} refer to: {joined}?"
    if status == "ambiguous" and candidates:
        return (
            f"Do you mean {ref_en} of the {candidates[0]}, "
            f"or {ref_en} of another Act?"
        )
    if note_form_mismatch:
        return (
            f"Which Act or law does {ref_en} refer to? "
            f"Your earlier topic was Form {ref_id}, which is not the same "
            f"as statutory {ref_en}."
        )
    return f"Which Act or law does {ref_en} refer to?"


def resolve_legal_reference(
    question: str,
    history: list[dict] | None = None,
    *,
    route: str | None = None,
) -> LegalRefResolution:
    """Resolve or request clarification for ambiguous legal references."""
    cleaned = (question or "").strip()
    if not cleaned:
        return LegalRefResolution(status="not_applicable", reason="empty")

    if (route or "").lower() in _SKIP_ROUTES:
        return LegalRefResolution(
            status="not_applicable",
            reason="skipped_route",
            original_question=cleaned,
        )

    bare = _extract_bare_ref(cleaned)
    if bare is None:
        return LegalRefResolution(
            status="not_applicable",
            reason="no_bare_legal_ref",
            original_question=cleaned,
        )

    kind, ref_id = bare
    lang = detect_language(cleaned)

    # Explicit Act in the current question → resolved (Example E / GST wale…).
    explicit = _explicit_acts_in_text(cleaned)
    if explicit:
        return LegalRefResolution(
            status="resolved",
            ref_kind=kind,
            ref_id=ref_id,
            resolved_act=explicit[0],
            candidate_acts=tuple(explicit),
            reason="explicit_act_in_question",
            original_question=cleaned,
        )

    # Forms in the current question with no Act are usually Income-tax forms
    # when phrased as "Form 16" alone — still ask if truly bare and multi-domain.
    # Focus P3-F on Section/Rule ambiguity; bare Form with IT cues in-question
    # already handled by explicit patterns. Bare "Form 16?" with empty history:
    if kind == "form":
        domains = _history_domains(history)
        if not history:
            msg = _build_message(
                status="insufficient",
                ref_kind=kind,
                ref_id=ref_id,
                candidates=[],
                language=lang,
            )
            return LegalRefResolution(
                status="insufficient",
                ref_kind=kind,
                ref_id=ref_id,
                message=msg,
                reason="bare_form_no_history",
                original_question=cleaned,
            )
        # Single IT-domain history → resolve as Income Tax form context.
        if len(domains) == 1 and domains[0][0] == "income_tax":
            return LegalRefResolution(
                status="resolved",
                ref_kind=kind,
                ref_id=ref_id,
                resolved_act="Income Tax Act",
                candidate_acts=("Income Tax Act",),
                reason="form_income_tax_antecedent",
                original_question=cleaned,
            )

    section_acts = (
        _history_section_acts(history, ref_id) if kind == "section" else []
    )
    domains = _history_domains(history)
    domain_keys = {d[0] for d in domains}
    form_ids = _form_ids_in_history(history)
    form_mismatch = kind == "section" and ref_id in form_ids and not section_acts

    # Example B: single grounded Act for this section, no competing domain.
    if len(section_acts) == 1 and len(domain_keys) <= 1:
        return LegalRefResolution(
            status="resolved",
            ref_kind=kind,
            ref_id=ref_id,
            resolved_act=section_acts[0],
            candidate_acts=tuple(section_acts),
            reason="single_grounded_act_in_history",
            original_question=cleaned,
        )

    # Reliable GST-only history that co-mentions this section (even without
    # repeating "CGST Act" wording) — still single-domain.
    if (
        kind == "section"
        and domain_keys == {"gst"}
        and section_acts == ["CGST Act"]
    ):
        return LegalRefResolution(
            status="resolved",
            ref_kind=kind,
            ref_id=ref_id,
            resolved_act="CGST Act",
            candidate_acts=("CGST Act",),
            reason="gst_domain_section_antecedent",
            original_question=cleaned,
        )

    # Example D / multi-domain: more than one plausible family.
    if len(domain_keys) >= 2 and kind in {"section", "rule"}:
        candidates: list[str] = []
        for act in section_acts:
            if act not in candidates:
                candidates.append(act)
        for _key, label in domains:
            # Only add domain labels already present; do not invent provisions.
            if label not in candidates and label not in {
                # Prefer Act names when we already have CGST Act
                "GST / CGST",
            }:
                # If CGST Act already listed, skip duplicate GST / CGST label.
                if act_overlap_skip(label, candidates):
                    continue
                candidates.append(label)
        # Replace GST / CGST with CGST Act when section was GST-grounded.
        candidates = _normalize_candidate_labels(candidates, section_acts)
        msg = _build_message(
            status="ambiguous",
            ref_kind=kind,
            ref_id=ref_id,
            candidates=candidates,
            language=lang,
        )
        return LegalRefResolution(
            status="ambiguous",
            ref_kind=kind,
            ref_id=ref_id,
            candidate_acts=tuple(candidates),
            message=msg,
            reason="competing_domains_in_history",
            original_question=cleaned,
        )

    # Multiple distinct section-grounded Acts even in one blob of history.
    if len(section_acts) >= 2:
        msg = _build_message(
            status="ambiguous",
            ref_kind=kind,
            ref_id=ref_id,
            candidates=section_acts,
            language=lang,
        )
        return LegalRefResolution(
            status="ambiguous",
            ref_kind=kind,
            ref_id=ref_id,
            candidate_acts=tuple(section_acts),
            message=msg,
            reason="multiple_grounded_acts",
            original_question=cleaned,
        )

    # Single grounded Act for this section (any domain mix already handled).
    if len(section_acts) == 1:
        return LegalRefResolution(
            status="resolved",
            ref_kind=kind,
            ref_id=ref_id,
            resolved_act=section_acts[0],
            candidate_acts=tuple(section_acts),
            reason="single_grounded_act_in_history",
            original_question=cleaned,
        )

    # Same section id appears as a Section (not merely Form N) under one domain.
    section_ids = _section_ids_in_history(history)
    if (
        kind == "section"
        and ref_id in section_ids
        and len(domains) == 1
        and domains[0][0] in _DOMAIN_TO_ACT
    ):
        act = _DOMAIN_TO_ACT[domains[0][0]]
        return LegalRefResolution(
            status="resolved",
            ref_kind=kind,
            ref_id=ref_id,
            resolved_act=act,
            candidate_acts=(act,),
            reason="single_domain_same_section_antecedent",
            original_question=cleaned,
        )

    # Example A: Form N history, bare Section N → do not assume GST / Form.
    if form_mismatch or (
        kind == "section"
        and domain_keys == {"income_tax"}
        and not section_acts
        and ref_id not in section_ids
    ):
        msg = _build_message(
            status="insufficient",
            ref_kind=kind,
            ref_id=ref_id,
            candidates=[],
            language=lang,
            note_form_mismatch=bool(form_mismatch or ref_id in form_ids),
        )
        return LegalRefResolution(
            status="insufficient",
            ref_kind=kind,
            ref_id=ref_id,
            message=msg,
            reason="form_context_not_section_act",
            original_question=cleaned,
        )

    # Example C: empty / no grounded Act.
    if not history or not domain_keys:
        msg = _build_message(
            status="insufficient",
            ref_kind=kind,
            ref_id=ref_id,
            candidates=[],
            language=lang,
        )
        return LegalRefResolution(
            status="insufficient",
            ref_kind=kind,
            ref_id=ref_id,
            message=msg,
            reason="no_history_or_act",
            original_question=cleaned,
        )

    # Single non-GST domain without a section co-mention → still insufficient.
    msg = _build_message(
        status="insufficient",
        ref_kind=kind,
        ref_id=ref_id,
        candidates=[],
        language=lang,
    )
    return LegalRefResolution(
        status="insufficient",
        ref_kind=kind,
        ref_id=ref_id,
        message=msg,
        reason="unbound_bare_reference",
        original_question=cleaned,
    )


def act_overlap_skip(label: str, candidates: list[str]) -> bool:
    if label == "GST / CGST" and any("CGST" in c or "GST" in c for c in candidates):
        return True
    if label == "Income Tax" and any("Income Tax" in c for c in candidates):
        return True
    if label == "Companies Act" and any("Companies" in c for c in candidates):
        return True
    return False


def _normalize_candidate_labels(
    candidates: list[str], section_acts: list[str]
) -> list[str]:
    out: list[str] = []
    for c in candidates:
        if c == "GST / CGST":
            c = "CGST Act" if "CGST Act" in section_acts else "GST / CGST"
        if c not in out:
            out.append(c)
    return out


def legal_clarification_response(resolution: LegalRefResolution) -> dict | None:
    """Build an orchestrate-compatible clarification payload, or None."""
    if not resolution.requires_clarification() or not resolution.message:
        return None
    return {
        "answer": resolution.message,
        "grounded": False,
        "model": "clarification",
        "sources": [],
        "web_sources": [],
        "answer_type": "clarification",
        "answer_source": "clarification",
        "confidence": "low",
        "warnings": ["legal_reference_clarification_required"],
        "legal_ref_resolution": resolution.to_api_dict(),
    }
