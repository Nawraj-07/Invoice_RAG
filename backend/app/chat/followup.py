"""Follow-up query rewrite and clarification helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.config import settings
from app.core.openai_client import get_openai_client
from app.chat.tokens import UsageAccumulator

# EN / Hinglish pronouns and demonstratives (word-boundary safe for Latin script).
_PRONOUN_RE = re.compile(
    r"\b("
    r"it|this|that|these|those|they|them|their|"
    r"uska|uski|uske|usko|iska|iski|iske|"
    r"yeh|ye|woh|vo|unka|unki|unko|"
    r"same|such"
    r")\b",
    re.I,
)

# Devanagari pronouns / demonstratives (no \b — use explicit class edges).
_HI_PRONOUN_RE = re.compile(
    r"(^|[^\w\u0900-\u097F])"
    r"(यह|वह|ये|वे|इस|उस|इसका|उसका|इसकी|उसकी|इसके|उसके|"
    r"इसको|उसको|इसे|उसे|इनका|उनका|उन्हीं|उसी)"
    r"([^\w\u0900-\u097F]|$)"
)

_CONTINUATION_RE = re.compile(
    r"^(and |also |what about |how about |what if |"
    r"explain more|more details|elaborate|continue|same for |"
    r"in that case|regarding that|about that|"
    r"aur |phir |uske bare|uska kya|uski kya|uske baare|"
    r"batao aur|aur batao|wo kaise|woh kaise)"
    r"",
    re.I,
)

_HI_CONTINUATION_RE = re.compile(
    r"^(और|फिर|उसके बारे|उस के बारे|वही|उसमें|इसमें)",
)

# Multilingual meta requests that still depend on prior turn context.
_META_FOLLOWUP_RE = re.compile(
    r"^(please\s+)?(answer|reply|respond|explain)\b.{0,48}\b(in english|in hindi|hinglish)\b"
    r"|\b(answer|reply)\s+in\s+(english|hindi)\b",
    re.I,
)

_TOPIC_RETURN_RE = re.compile(
    r"\b("
    r"going back|back to|returning to|return to|revisit|"
    r"earlier (question|topic|point|one)|"
    r"previous (question|topic|point)|"
    r"my earlier|pehle wala|pehle wali|pehle ka|"
    r"wapas|phir se pehle|pehle wale|pehle wali"
    r")\b"
    r"|(^|[^\w\u0900-\u097F])(वापस|पहले वाले|पहले वाली|फिर से पहले)"
    r"([^\w\u0900-\u097F]|$)",
    re.I,
)

# Coarse domain families for related_independent vs new (not a second scorer).
_DOMAIN_TOKEN_MAP: dict[str, frozenset[str]] = {
    "gst": frozenset(
        {
            "gst",
            "itc",
            "cgst",
            "sgst",
            "igst",
            "gstr",
            "invoice",
            "blocked",
            "credit",
            "2b",
            "3b",
            "reconcile",
        }
    ),
    "income_tax": frozenset(
        {
            "44ab",
            "44ad",
            "44ada",
            "tds",
            "audit",
            "turnover",
            "presumptive",
            "form",
            "traces",
        }
    ),
    "companies": frozenset(
        {"auditor", "board", "139", "companies", "appointment", "director"}
    ),
    "emi": frozenset(
        {"emi", "tenure", "principal", "installment", "instalment", "loan", "formula"}
    ),
}

ConversationLabel = str  # followup | new | related_independent | topic_return

_ASSISTANT_REF_RE = re.compile(
    r"\b("
    r"you mentioned|you said|you told|your (answer|reply|response)|"
    r"the threshold|that (threshold|limit|amount|figure|number|rate)|"
    r"woh (limit|threshold|amount)|us limit|usi limit"
    r")\b",
    re.I,
)

# Distinctive legal / technical references (avoid bare 1–2 digit false matches).
_LEGAL_REF_RE = re.compile(
    r"\b(?:"
    r"cgst|sgst|igst"
    r")\b"
    r"|\b(?:section|sec\.?|u/s)\s*\d+[a-z0-9().]*"
    r"|\brule\s*\d+[a-z0-9().]*"
    r"|\bform\s*\d+[a-z]*"
    r"|\bgstr[-\s]?\d+[a-z]?"
    r"|\b(?:44ab|44ad|44ada|139(?:\s*\(\d+\))?|17\s*\(\s*5\s*\))"
    r"|\b\d{2,3}\s*[\-]?\s*days?\b"
    r"|\b\d+(?:\.\d+)?\s*%"
    r"|\bitc\b",
    re.I,
)

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u0900-\u097F]+", re.I)

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "to",
        "of",
        "in",
        "on",
        "for",
        "and",
        "or",
        "if",
        "with",
        "by",
        "from",
        "as",
        "at",
        "it",
        "this",
        "that",
        "these",
        "those",
        "what",
        "when",
        "where",
        "which",
        "who",
        "how",
        "why",
        "can",
        "could",
        "would",
        "should",
        "please",
        "explain",
        "tell",
        "me",
        "my",
        "your",
        "our",
        "about",
        "under",
        "into",
        "do",
        "does",
        "did",
        "ka",
        "ki",
        "ke",
        "ko",
        "se",
        "mein",
        "main",
        "hai",
        "hain",
        "ho",
        "hota",
        "hoti",
        "kya",
        "kyun",
        "kaise",
        "kaisa",
        "batao",
        "bata",
        "karo",
        "kar",
        "aur",
        "ya",
        "par",
        "per",
        "ek",
        "again",
        "earlier",
        "previous",
        "going",
        "back",
        "question",
        "mentioned",
    }
)

# Bounded window: enough for 2–5 turn references without scanning forever.
_ANTECEDENT_WINDOW = 12
_HIGH_CONFIDENCE = 0.72
_MEDIUM_CONFIDENCE = 0.48
_MIN_MARGIN = 0.10


@dataclass(frozen=True)
class AntecedentDecision:
    """Result of bounded multi-turn antecedent selection."""

    confidence: str  # high | medium | low
    content: str | None
    role: str | None
    score: float
    reason: str
    index: int | None = None


@dataclass(frozen=True)
class ConversationTurnClassification:
    """Deterministic topic-shift / return classification (P3-C)."""

    label: ConversationLabel  # followup | new | related_independent | topic_return
    confidence: str  # high | medium | low
    antecedent: AntecedentDecision | None
    reason: str
    signals: tuple[str, ...] = ()


def _fold_token(token: str) -> str:
    t = (token or "").lower()
    if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def _content_tokens(text: str) -> set[str]:
    tokens = {_fold_token(t) for t in _TOKEN_RE.findall(text or "")}
    # Drop bare numbers — they cause Form 16 ↔ Section 16 false overlap.
    return {
        t
        for t in tokens
        if t not in _STOPWORDS and len(t) > 1 and not t.isdigit()
    }


def _topic_overlap(question: str, prior: str) -> float:
    """Fraction of current content tokens also present in prior turn."""
    q = _content_tokens(question)
    p = _content_tokens(prior)
    if not q or not p:
        return 0.0
    return len(q & p) / float(len(q))


def _normalize_ref(ref: str) -> str:
    return re.sub(r"\s+", " ", (ref or "").strip().lower())


def _extract_legal_refs(text: str) -> set[str]:
    return {_normalize_ref(m.group(0)) for m in _LEGAL_REF_RE.finditer(text or "")}


def _ref_families(ref: str) -> set[str]:
    """Coarse family tags so Form 16 ≠ Section 16."""
    r = _normalize_ref(ref)
    families: set[str] = set()
    if r.startswith("form"):
        families.add("form")
        num = re.search(r"form\s*(\d+[a-z]*)", r)
        if num:
            families.add(f"form:{num.group(1)}")
    if "section" in r or r.startswith("sec") or r.startswith("u/s"):
        families.add("section")
        num = re.search(r"(?:section|sec\.?|u/s)\s*(\d+[a-z0-9().]*)", r)
        if num:
            families.add(f"section:{num.group(1)}")
    if r.startswith("rule"):
        families.add("rule")
    if "gstr" in r:
        families.add("gstr")
    if r in {"itc", "cgst", "sgst", "igst"} or r.startswith(("cgst", "sgst", "igst")):
        families.add("gst")
    if "day" in r:
        families.add("days")
    if "%" in r:
        families.add("percent")
    if re.fullmatch(r"44ab|44ad|44ada", r) or "44ab" in r:
        families.add("44ab")
    return families


def _refs_compatible(q_ref: str, prior_ref: str) -> bool:
    qf = _ref_families(q_ref)
    pf = _ref_families(prior_ref)
    if not qf or not pf:
        return _normalize_ref(q_ref) == _normalize_ref(prior_ref)
    # Form-N must not satisfy Section-N (and vice versa).
    if "form" in qf and "section" in pf and "form" not in pf:
        return False
    if "section" in qf and "form" in pf and "section" not in pf:
        return False
    if qf & pf:
        # Same numeric section/form id when both specify one.
        q_ids = {x for x in qf if x.startswith(("section:", "form:"))}
        p_ids = {x for x in pf if x.startswith(("section:", "form:"))}
        if q_ids and p_ids and not (q_ids & p_ids):
            return False
        return True
    return _normalize_ref(q_ref) == _normalize_ref(prior_ref)


def _shared_distinctive_refs(question: str, prior: str) -> list[str]:
    """Return compatible shared legal/technical refs (no bare-digit matching)."""
    q_refs = _extract_legal_refs(question)
    p_refs = _extract_legal_refs(prior)
    if not q_refs or not p_refs:
        # Also allow distinctive multi-word phrases present verbatim.
        shared: list[str] = []
        prior_l = (prior or "").lower()
        for phrase in ("180-day", "180 day", "180 days", "blocked credit", "input tax"):
            if phrase in (question or "").lower() and phrase in prior_l:
                shared.append(phrase)
        return shared

    shared = []
    for qr in q_refs:
        for pr in p_refs:
            if _refs_compatible(qr, pr):
                shared.append(qr)
                break
        else:
            # Substring fallback only for longer distinctive refs already normalized.
            prior_l = (prior or "").lower()
            if len(qr) >= 6 and qr in prior_l and not qr.startswith("form"):
                # "section 16" in prior text is ok; checked via families when both parsed.
                if "section" in qr and "form" in prior_l and "section" not in prior_l:
                    continue
                shared.append(qr)
    return shared


def _shared_refs(question: str, prior: str) -> bool:
    return bool(_shared_distinctive_refs(question, prior))


def _last_user_content(history: list[dict] | None) -> str | None:
    for item in reversed(history or []):
        if (item.get("role") or "").strip().lower() != "user":
            continue
        text = (item.get("content") or "").strip()
        if text:
            return text
    return None


def _history_turns(history: list[dict] | None) -> list[tuple[int, str, str]]:
    turns: list[tuple[int, str, str]] = []
    for idx, item in enumerate(history or []):
        role = (item.get("role") or "").strip().lower()
        content = (item.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        turns.append((idx, role, content))
    if len(turns) > _ANTECEDENT_WINDOW:
        turns = turns[-_ANTECEDENT_WINDOW:]
    return turns


def _has_linguistic_followup_cue(question: str) -> bool:
    return bool(
        _PRONOUN_RE.search(question)
        or _HI_PRONOUN_RE.search(question)
        or _CONTINUATION_RE.search(question)
        or _HI_CONTINUATION_RE.search(question)
        or _META_FOLLOWUP_RE.search(question)
        or _TOPIC_RETURN_RE.search(question)
        or _ASSISTANT_REF_RE.search(question)
    )


def _domains_in_text(text: str) -> set[str]:
    tokens = _content_tokens(text)
    refs = _extract_legal_refs(text)
    domains: set[str] = set()
    for domain, vocab in _DOMAIN_TOKEN_MAP.items():
        if tokens & vocab:
            domains.add(domain)
    joined_refs = " ".join(refs)
    if any(x in joined_refs for x in ("gstr", "cgst", "sgst", "igst", "itc")):
        domains.add("gst")
    if any(x in joined_refs for x in ("44ab", "44ad", "44ada")) or any(
        r.startswith("form") for r in refs
    ):
        domains.add("income_tax")
    if "139" in joined_refs:
        domains.add("companies")
    # Section 16 alone is ambiguous — only count GST if CGST/ITC/GST nearby.
    lower = (text or "").lower()
    if re.search(r"\b(cgst|gst|itc).{0,24}section\s*16\b|\bsection\s*16\b.{0,24}(itc|gst|cgst)", lower):
        domains.add("gst")
    return domains


def _history_domains(turns: list[tuple[int, str, str]]) -> set[str]:
    domains: set[str] = set()
    for _idx, _role, content in turns:
        domains |= _domains_in_text(content)
    return domains


def _explicit_domain_switch(question: str, antecedent_content: str | None) -> bool:
    """True when current question and antecedent sit in disjoint specialist domains."""
    if not antecedent_content:
        return False
    q_domains = _domains_in_text(question)
    a_domains = _domains_in_text(antecedent_content)
    if not q_domains or not a_domains:
        return False
    return q_domains.isdisjoint(a_domains)


def _score_turn(
    question: str,
    *,
    role: str,
    content: str,
    is_latest_user: bool,
    linguistic_cue: bool,
) -> float:
    """Score one history turn as a potential antecedent (not recency-only)."""
    score = 0.0
    q_tokens = _content_tokens(question)
    c_tokens = _content_tokens(content)
    overlap = _topic_overlap(question, content)

    shared = _shared_distinctive_refs(question, content)
    if shared:
        score += min(0.55, 0.28 * len(shared))

    if overlap >= 0.34:
        score += 0.40 * overlap
    elif overlap >= 0.20:
        score += 0.20 * overlap

    # Explicit topic tokens from the question that appear in this turn.
    topical_hits = q_tokens & c_tokens
    strong = {
        "itc",
        "emi",
        "gst",
        "cgst",
        "audit",
        "threshold",
        "blocked",
        "credits",
        "gstr",
        "reconcile",
        "auditor",
        "invoice",
    }
    if topical_hits & strong:
        score += 0.22
    elif topical_hits:
        score += 0.08

    if _TOPIC_RETURN_RE.search(question):
        # Prefer turns that mention the topic the user named (e.g. ITC).
        named = q_tokens & c_tokens & strong
        if named:
            score += 0.45
        elif "itc" in q_tokens and "itc" in c_tokens:
            score += 0.45

    if _ASSISTANT_REF_RE.search(question) and role == "assistant":
        assistant_cues = {
            "threshold",
            "crore",
            "limit",
            "turnover",
            "percent",
            "rate",
            "amount",
            "44ab",
        }
        if c_tokens & assistant_cues or re.search(
            r"\b\d+\s*crore\b|\bthreshold\b|\b44ab\b", content, re.I
        ):
            score += 0.55
        else:
            score += 0.15

    # Soft boost for linguistic follow-ups only when this is the latest user
    # turn and no stronger older match will outrank it via content/refs.
    if linguistic_cue and is_latest_user and role == "user":
        score += 0.35

    # Tiny recency tie-breaker only (never decisive alone).
    score += 0.01
    return score


def select_antecedent(
    question: str,
    history: list[dict] | None,
) -> AntecedentDecision:
    """Pick a history turn for follow-up context with confidence gating.

    high → safe to rewrite using selected turn
    medium → follow-up-ish but do not aggressively rewrite
    low → leave original query unchanged
    """
    cleaned = (question or "").strip()
    turns = _history_turns(history)
    if not cleaned or not turns:
        return AntecedentDecision("low", None, None, 0.0, "no_history", None)

    linguistic = _has_linguistic_followup_cue(cleaned)
    latest_user_idx = None
    for idx, role, _content in reversed(turns):
        if role == "user":
            latest_user_idx = idx
            break

    scored: list[tuple[float, int, str, str]] = []
    for idx, role, content in turns:
        # Hard veto: bare "Section N?" must not bind Form-N-only history.
        if re.fullmatch(r"section\s*\d+[a-z]?\??", cleaned, flags=re.I):
            prior_refs = _extract_legal_refs(content)
            prior_l = content.lower()
            only_form = any(r.startswith("form") for r in prior_refs) or (
                "form" in prior_l and "section" not in prior_l
            )
            has_section = any("section" in r for r in prior_refs) or (
                "section" in prior_l
            )
            if only_form and not has_section:
                continue

        s = _score_turn(
            cleaned,
            role=role,
            content=content,
            is_latest_user=(idx == latest_user_idx),
            linguistic_cue=linguistic,
        )
        scored.append((s, idx, role, content))

    if not scored:
        return AntecedentDecision("low", None, None, 0.0, "all_vetoed", None)

    # Prefer user turns on score ties (stable, question-shaped antecedents).
    scored.sort(key=lambda t: (t[0], 1 if t[2] == "user" else 0, t[1]), reverse=True)
    best_score, best_idx, best_role, best_content = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    margin = best_score - second

    # Immediate linguistic follow-ups: latest user is a safe default when no
    # older turn has a clearly stronger distinctive match.
    if (
        linguistic
        and best_role == "user"
        and best_idx == latest_user_idx
        and best_score >= 0.34
        and second < _MEDIUM_CONFIDENCE
    ):
        return AntecedentDecision(
            "high",
            best_content,
            best_role,
            best_score,
            "linguistic_latest_user",
            best_idx,
        )

    # Clear assistant-coreference ("threshold you mentioned") with entity support.
    if (
        _ASSISTANT_REF_RE.search(cleaned)
        and best_role == "assistant"
        and best_score >= _MEDIUM_CONFIDENCE
        and margin >= 0.08
    ):
        return AntecedentDecision(
            "high",
            best_content,
            best_role,
            best_score,
            "assistant_entity_ref",
            best_idx,
        )

    if best_score >= _HIGH_CONFIDENCE and (
        margin >= _MIN_MARGIN or best_score >= 0.90
    ):
        return AntecedentDecision(
            "high",
            best_content,
            best_role,
            best_score,
            "high_margin_or_peak",
            best_idx,
        )

    # Near-tied high scores on the same legal ref → prefer user, still high.
    if best_score >= _HIGH_CONFIDENCE and second >= (_HIGH_CONFIDENCE - 0.05):
        for score, idx, role, content in scored:
            if role == "user" and score >= (_HIGH_CONFIDENCE - 0.05):
                return AntecedentDecision(
                    "high", content, role, score, "tied_prefer_user", idx
                )
        return AntecedentDecision(
            "high",
            best_content,
            best_role,
            best_score,
            "tied_high_ok",
            best_idx,
        )

    if best_score >= _HIGH_CONFIDENCE:
        return AntecedentDecision(
            "medium",
            best_content,
            best_role,
            best_score,
            "high_but_ambiguous",
            best_idx,
        )
    if best_score >= _MEDIUM_CONFIDENCE:
        return AntecedentDecision(
            "medium", best_content, best_role, best_score, "medium", best_idx
        )
    return AntecedentDecision("low", None, None, best_score, "low", None)


def classify_conversation_turn(
    question: str,
    history: list[dict] | None,
) -> ConversationTurnClassification:
    """Classify how the current question relates to bounded chat history.

    Reuses P3-B ``select_antecedent`` scores — does not invent a second scorer.
    Uncertain cases stay conservative (prefer ``new`` / no rewrite).
    """
    cleaned = (question or "").strip()
    turns = _history_turns(history)
    signals: list[str] = []

    if not cleaned:
        return ConversationTurnClassification(
            "new", "high", None, "empty_question", ("empty",)
        )
    if not turns:
        return ConversationTurnClassification(
            "new", "high", None, "no_history", ("no_history",)
        )

    antecedent = select_antecedent(cleaned, history)
    topic_return = bool(_TOPIC_RETURN_RE.search(cleaned))
    linguistic = _has_linguistic_followup_cue(cleaned)
    assistant_ref = bool(_ASSISTANT_REF_RE.search(cleaned))
    q_domains = _domains_in_text(cleaned)
    h_domains = _history_domains(turns)
    shared_domains = q_domains & h_domains

    latest_user_idx = None
    for idx, role, _content in reversed(turns):
        if role == "user":
            latest_user_idx = idx
            break

    if topic_return:
        signals.append("topic_return_cue")
    if linguistic:
        signals.append("linguistic_cue")
    if assistant_ref:
        signals.append("assistant_ref_cue")
    if shared_domains:
        signals.append("shared_domain:" + ",".join(sorted(shared_domains)))
    if antecedent.confidence != "low":
        signals.append(f"antecedent_{antecedent.confidence}")

    # P3-G: current question signals a different specialist domain than the
    # high antecedent → treat as explicit switch (do not rewrite/inherit).
    if (
        antecedent.confidence == "high"
        and antecedent.content
        and not topic_return
        and _explicit_domain_switch(cleaned, antecedent.content)
    ):
        return ConversationTurnClassification(
            "new",
            "high",
            None,
            "explicit_domain_switch",
            tuple(signals + ["domain_switch"]),
        )

    # Explicit return to an older topic (cue + safe older/high antecedent).
    if topic_return and antecedent.confidence == "high" and antecedent.content:
        older = (
            antecedent.index is not None
            and latest_user_idx is not None
            and antecedent.index < latest_user_idx
        )
        if older or antecedent.reason in {
            "high_margin_or_peak",
            "tied_prefer_user",
            "tied_high_ok",
        }:
            return ConversationTurnClassification(
                "topic_return",
                "high",
                antecedent,
                "explicit_return_with_antecedent",
                tuple(signals + (["older_antecedent"] if older else [])),
            )
        # Return phrase but weak bind — do not force rewrite.
        return ConversationTurnClassification(
            "topic_return",
            "medium",
            antecedent,
            "return_cue_uncertain_antecedent",
            tuple(signals),
        )

    # Safe continuation / coreference of active or selected context.
    if antecedent.confidence == "high" and antecedent.content:
        return ConversationTurnClassification(
            "followup",
            "high",
            antecedent,
            antecedent.reason or "high_antecedent",
            tuple(signals),
        )

    if linguistic or assistant_ref:
        # Cue present but antecedent not high → uncertain follow-up; no rewrite.
        return ConversationTurnClassification(
            "followup",
            "medium" if antecedent.confidence == "medium" else "low",
            antecedent if antecedent.content else None,
            "linguistic_without_high_antecedent",
            tuple(signals),
        )

    # Self-contained question in a shared coarse domain → related_independent.
    prior = _last_user_content(history)
    distinctive_self = bool(_extract_legal_refs(cleaned)) or len(
        _content_tokens(cleaned)
    ) >= 3
    if (
        distinctive_self
        and shared_domains
        and antecedent.confidence != "high"
        and not (prior and _topic_overlap(cleaned, prior) >= 0.34)
    ):
        return ConversationTurnClassification(
            "related_independent",
            "high",
            None,
            "shared_domain_self_contained",
            tuple(signals),
        )

    # Compatible shared refs against last user still count as followup (P1).
    if prior and _shared_refs(cleaned, prior):
        return ConversationTurnClassification(
            "followup",
            "medium",
            AntecedentDecision(
                "medium", prior, "user", 0.5, "shared_refs_last_user", latest_user_idx
            ),
            "shared_refs_last_user",
            tuple(signals + ["shared_refs"]),
        )
    if prior and _topic_overlap(cleaned, prior) >= 0.34:
        return ConversationTurnClassification(
            "followup",
            "medium",
            AntecedentDecision(
                "medium", prior, "user", 0.5, "overlap_last_user", latest_user_idx
            ),
            "overlap_last_user",
            tuple(signals + ["topic_overlap"]),
        )

    # Ambiguous bare statute with no safe antecedent → new (no invented Act).
    if re.fullmatch(r"section\s*\d+[a-z]?\??", cleaned, flags=re.I):
        return ConversationTurnClassification(
            "new",
            "medium",
            None,
            "ambiguous_section_no_safe_antecedent",
            tuple(signals + ["ambiguous_section"]),
        )

    return ConversationTurnClassification(
        "new",
        "high",
        None,
        "unrelated_or_no_safe_link",
        tuple(signals),
    )


def looks_like_followup(question: str, history: list[dict] | None) -> bool:
    """True when classification is followup or topic_return (rewrite candidates).

    ``related_independent`` and ``new`` stay False so retrieval uses the
    original query. Short unrelated questions alone are never follow-ups.
    """
    result = classify_conversation_turn(question, history)
    return result.label in {"followup", "topic_return"}


def rewrite_followup_for_retrieval(
    question: str,
    history: list[dict] | None,
    *,
    usage: UsageAccumulator | None = None,
    classification: ConversationTurnClassification | None = None,
) -> str:
    """Return a standalone retrieval query for follow-ups / topic returns.

    Only ``followup`` / ``topic_return`` with **high** classification confidence
    and a high-confidence antecedent are rewritten. ``related_independent``,
    ``new``, and uncertain cases keep the original query.
    """
    cleaned = (question or "").strip()
    if not settings.FOLLOWUP_REWRITE_ENABLED:
        return cleaned

    result = classification or classify_conversation_turn(cleaned, history)
    if result.label not in {"followup", "topic_return"}:
        return cleaned
    if result.confidence != "high":
        return cleaned

    decision = result.antecedent or select_antecedent(cleaned, history)
    if decision.confidence != "high" or not decision.content:
        return cleaned

    prior = decision.content.strip()
    if not prior:
        return cleaned

    # Deterministic: keep the current question; attach selected context only.
    base = f"{prior} — follow-up: {cleaned}"
    # usage is None → metadata-only compose (no paid rewrite before retrieval).
    if (
        usage is None
        or not settings.FOLLOWUP_REWRITE_LLM_ENABLED
        or not settings.OPENAI_API_KEY
    ):
        return base

    try:
        client = get_openai_client(timeout=30.0)
        response = client.chat.completions.create(
            model=settings.CHAT_MODEL_SIMPLE,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Rewrite the follow-up into one standalone English search "
                        "query for CA/tax document retrieval. Keep section/rule "
                        "numbers. Output ONLY the query."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Prior context: {prior}\n" f"Follow-up: {cleaned}"
                    ),
                },
            ],
            temperature=0,
            max_tokens=120,
        )
        if usage is not None:
            usage.add_from_response(response, model=settings.CHAT_MODEL_SIMPLE)
        text = (response.choices[0].message.content or "").strip()
        return text or base
    except Exception:
        return base


_FOLLOWUP_JOIN = " — follow-up: "


def compose_retrieval_query(
    question: str,
    history: list[dict] | None,
    *,
    normalized_query: str | None = None,
    usage: UsageAccumulator | None = None,
) -> tuple[str, ConversationTurnClassification]:
    """Build a retrieval query from P3-C classification + optional translation.

    - ``related_independent`` / ``new`` → normalized (or original) only; no history.
    - ``followup`` / ``topic_return`` (high) → antecedent + normalized current tail.
    - Uncertain confidence → normalized/original without aggressive rewrite.

    Does not mutate or replace the caller's original question.
    """
    cleaned = (question or "").strip()
    classification = classify_conversation_turn(cleaned, history)
    norm = (normalized_query or cleaned).strip() or cleaned

    if classification.label in {"related_independent", "new"}:
        return norm, classification
    if classification.confidence != "high":
        return norm, classification

    rewritten = rewrite_followup_for_retrieval(
        cleaned,
        history,
        usage=usage,
        classification=classification,
    )
    if rewritten == cleaned:
        return norm, classification

    # Prefer language-normalized current question in the follow-up tail so
    # Hindi/Hinglish retrieval can stay English without dropping antecedent.
    if norm != cleaned and _FOLLOWUP_JOIN in rewritten:
        prior, _sep, _tail = rewritten.partition(_FOLLOWUP_JOIN)
        return f"{prior}{_FOLLOWUP_JOIN}{norm}", classification
    return rewritten, classification


def should_clarify(
    *,
    resolution_status: str | None,
    confidence: float | None,
    route: str | None,
) -> bool:
    if not settings.CLARIFICATION_ENABLED:
        return False
    if route in {"conversational", "calculation", "writing"}:
        return False
    status = (resolution_status or "").lower()
    if status in {"ambiguous", "unknown"}:
        return True
    if confidence is not None and confidence < float(
        settings.CLARIFICATION_MIN_CONFIDENCE
    ):
        return True
    return False


def clarification_message(question: str, *, domain_hint: str | None = None) -> str:
    hint = f" (related area: {domain_hint})" if domain_hint else ""
    return (
        "I want to make sure I answer the right question"
        f"{hint}. Could you clarify whether you need:\n"
        "1) Firm-document guidance with citations, or\n"
        "2) General professional explanation, or\n"
        "3) A calculation / worked example?\n\n"
        f"Your question so far: {question.strip()}"
    )
