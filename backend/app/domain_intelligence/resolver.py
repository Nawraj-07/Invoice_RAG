"""Deterministic domain/topic resolver (D3).

Does NOT replace the chat route classifier. Scoring is explainable and
heuristic — confidence is not a calibrated probability.

Methodology (priority signals):
1. Exact topic alias (phrase / word-boundary)
2. Legal reference identifiers (section/rule/form cues from pack config)
3. Topic keywords + retrieval search_terms
4. Domain name / metadata tags
5. Related-topic / conversation follow-up boost (weak)

Ambiguity: top two candidates in different domains within margin → ambiguous.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.chat.language import detect_language
from app.core.config import settings
from app.domain_intelligence.registry import DomainRegistry, get_registry
from app.domain_intelligence.resolution import (
    CandidateMatch,
    DomainResolution,
)
from app.domain_intelligence.schemas import DomainPack, DomainTopic


@dataclass
class _TopicScore:
    pack: DomainPack
    topic: DomainTopic
    score: float = 0.0
    matched_aliases: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)
    matched_references: list[str] = field(default_factory=list)


def _norm(text: str) -> str:
    t = (text or "").lower()
    t = t.replace("–", "-").replace("—", "-")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _contains_phrase(haystack: str, needle: str) -> bool:
    n = _norm(needle)
    if not n or len(n) < 2:
        return False
    h = _norm(haystack)
    if " " in n or "-" in n or "/" in n:
        return n in h
    # Single token: word-boundary-ish (allow punctuation edges)
    return re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", h) is not None


# Tokens too generic to score from legal identifiers / domain tags / search frags.
_GENERIC_MATCH_STOPWORDS = frozenset(
    {
        "act",
        "rules",
        "rule",
        "section",
        "companies",
        "company",
        "cgst",
        "sgst",
        "igst",
        "audit",
        "banks",
        "bank",
        "guidance",
        "note",
        "framework",
        "standard",
        "standards",
        "applicable",
        "entity",
        "specific",
        "practice",
        "themes",
        "other",
        "tax",
        "income",
        "gst",
        "accounting",
        "financial",
        "statement",
        "statements",
        "input",
        "credit",
        "claims",
        "claim",
        "under",
        "with",
        "from",
        "that",
        "this",
        "when",
        "what",
        "how",
        "the",
        "and",
        "for",
        "invoice",  # alone too broad across GST topics
        "payment",
        "present",
        "appropriate",
        "sufficient",
        "related",
        "explain",
        "using",
        "method",
        "concept",
    }
)


def _legal_cues(identifier: str) -> list[str]:
    """Derive matchable cues from a legal reference identifier string."""
    raw = identifier or ""
    cues: list[str] = []
    low = raw.lower()
    # Prefer structured cues over dumping the full verbose identifier.
    # section 16 / s.16 / s16
    for m in re.finditer(
        r"(?:section|sec\.?|s\.?)\s*(\d+[a-z]?(?:\([0-9a-z]+\))?)",
        low,
        re.I,
    ):
        num = m.group(1)
        cues.extend([f"section {num}", f"s.{num}", f"s{num}", f"sec {num}"])
    for m in re.finditer(r"(?:rule|r\.?)\s*(\d+[a-z]?)", low, re.I):
        num = m.group(1)
        cues.extend([f"rule {num}", f"r.{num}", f"r{num}"])
    # bare form / schedule codes
    for m in re.finditer(
        r"\b(gstr[\s-]*\d+[a-z]?|44ab|44ad|44ada|139(?:\s*\(\s*6\s*\))?|adt-1)\b",
        low,
    ):
        cues.append(m.group(1).replace(" ", ""))
        cues.append(m.group(1))
    # Multi-word distinctive phrases from identifier (length helps specificity)
    if "e-invoice" in low or "einvoice" in low.replace("-", ""):
        cues.extend(["e-invoice", "einvoice", "e invoicing"])
    if "gstr-1" in low or "gstr1" in low.replace("-", ""):
        cues.extend(["gstr-1", "gstr1"])
    if "gstr-3b" in low or "gstr3b" in low.replace("-", ""):
        cues.extend(["gstr-3b", "gstr3b"])
    # Distinctive tokens only (skip generic CA vocabulary)
    for tok in re.findall(r"[a-z0-9()]{5,}", low):
        if tok in _GENERIC_MATCH_STOPWORDS:
            continue
        if tok.isdigit():
            continue
        cues.append(tok)
    # Full identifier only if short and specific (avoid long prose refs)
    if 3 <= len(low) <= 24 and low not in _GENERIC_MATCH_STOPWORDS:
        cues.append(low)
    # dedupe preserve order
    out: list[str] = []
    seen: set[str] = set()
    for c in cues:
        c2 = _norm(c)
        if c2 and c2 not in seen and c2 not in _GENERIC_MATCH_STOPWORDS:
            seen.add(c2)
            out.append(c2)
    return out


def _followup_boost_eligible(question: str) -> bool:
    q = _norm(question)
    if len(q.split()) <= 8 and re.match(
        r"^(what about|and |also |uske|uska|aur |blocked|same|continue|further)\b",
        q,
    ):
        return True
    if len(q.split()) <= 5:
        return True
    return False


def _prior_user_text(history: list[dict] | None) -> str | None:
    if not history:
        return None
    for item in reversed(history):
        if (item.get("role") or "").lower() == "user":
            content = (item.get("content") or "").strip()
            if content:
                return content
    return None


def _inheritance_prior_text(
    *,
    history: list[dict] | None,
    question: str,
    conversation_label: str | None,
    conversation_confidence: str | None,
    antecedent_text: str | None,
) -> tuple[str | None, str]:
    """Decide which prior text (if any) may boost domain scores (P3-G).

    Returns ``(prior_text, policy_reason)``. Explicit current-query scoring
    always runs first; this only gates the weak follow-up boost.
    """
    label = (conversation_label or "").strip().lower()
    conf = (conversation_confidence or "").strip().lower()
    ant = (antecedent_text or "").strip() or None

    # related_independent / new → never inherit prior domain via boost.
    if label in {"related_independent", "new"}:
        return None, f"no_inherit:{label or 'new'}"

    # High-confidence follow-up / topic-return → inherit selected antecedent.
    if label in {"followup", "topic_return"} and conf == "high":
        prior = ant or _prior_user_text(history)
        if prior:
            return prior, f"inherit:{label}_antecedent"
        return None, f"no_prior:{label}"

    # Classification absent (legacy callers) → prior heuristic.
    if not label and history and _followup_boost_eligible(question):
        prior = _prior_user_text(history)
        if prior:
            return prior, "inherit:legacy_followup_boost"
        return None, "no_prior:legacy"

    # Medium/low followup or unlabeled non-eligible → do not boost.
    if label:
        return None, f"no_inherit:{label}_{conf or 'unknown'}"
    return None, "no_inherit:default"


class DomainTopicResolver:
    """Resolve domain + topic from enabled D2 packs."""

    def __init__(self, registry: DomainRegistry | None = None) -> None:
        self._registry = registry or get_registry()

    def resolve(
        self,
        question: str,
        *,
        history: list[dict] | None = None,
        conversation_label: str | None = None,
        conversation_confidence: str | None = None,
        antecedent_text: str | None = None,
    ) -> DomainResolution:
        cleaned = (question or "").strip()
        lang = detect_language(cleaned)
        if not cleaned:
            return DomainResolution(
                resolution_status="unknown",
                resolution_reason="Empty question.",
                query_language=lang,
            )

        packs = [p for p in self._registry.list_enabled() if p.enabled]
        if not packs:
            return DomainResolution(
                resolution_status="disabled",
                resolution_reason="No enabled domain packs available.",
                query_language=lang,
            )

        scores = self._score_all(cleaned, packs)
        prior, _inherit_reason = _inheritance_prior_text(
            history=history,
            question=cleaned,
            conversation_label=conversation_label,
            conversation_confidence=conversation_confidence,
            antecedent_text=antecedent_text,
        )
        if prior and prior.strip().lower() != cleaned.lower():
            prior_scores = self._score_all(prior, packs)
            if prior_scores:
                top_prior = prior_scores[0]
                boost = float(settings.DOMAIN_RESOLVER_FOLLOWUP_BOOST)
                for s in scores:
                    if (
                        s.pack.id == top_prior.pack.id
                        and s.topic.id == top_prior.topic.id
                    ):
                        s.score += boost
                        s.matched_keywords.append("(follow_up_context)")
                        break
                scores.sort(key=lambda x: x.score, reverse=True)

        # Drop disabled topics (already skipped) and zero scores
        scores = [s for s in scores if s.score > 0]
        if not scores:
            return DomainResolution(
                resolution_status="unknown",
                resolution_reason="No alias/keyword/reference signals matched enabled packs.",
                query_language=lang,
            )

        min_topic = float(settings.DOMAIN_RESOLVER_TOPIC_MIN_SCORE)
        min_domain = float(settings.DOMAIN_RESOLVER_DOMAIN_MIN_SCORE)
        margin = float(settings.DOMAIN_RESOLVER_AMBIGUITY_MARGIN)
        top = scores[0]

        # Domain-level aggregate for domain_only
        domain_best: dict[str, _TopicScore] = {}
        for s in scores:
            cur = domain_best.get(s.pack.id)
            if cur is None or s.score > cur.score:
                domain_best[s.pack.id] = s

        domain_ranked = sorted(domain_best.values(), key=lambda x: x.score, reverse=True)

        alternatives_domains = [
            CandidateMatch(
                domain_id=s.pack.id,
                domain_name=s.pack.name,
                topic_id=s.topic.id,
                topic_name=s.topic.name,
                score=round(s.score, 2),
                matched_aliases=s.matched_aliases[:5],
                matched_keywords=s.matched_keywords[:8],
                matched_references=s.matched_references[:5],
            )
            for s in domain_ranked[1:4]
        ]
        alternatives_topics = [
            CandidateMatch(
                domain_id=s.pack.id,
                domain_name=s.pack.name,
                topic_id=s.topic.id,
                topic_name=s.topic.name,
                score=round(s.score, 2),
                matched_aliases=s.matched_aliases[:5],
                matched_keywords=s.matched_keywords[:8],
                matched_references=s.matched_references[:5],
            )
            for s in scores[1:5]
            if s.pack.id == top.pack.id or True
        ][:5]

        # Ambiguous across domains
        if len(domain_ranked) >= 2:
            d0, d1 = domain_ranked[0], domain_ranked[1]
            if (
                d0.pack.id != d1.pack.id
                and d0.score >= min_domain
                and (d0.score - d1.score) < margin
                and d1.score >= min_domain * 0.75
            ):
                return DomainResolution(
                    domain_id=None,
                    domain_name=None,
                    topic_id=None,
                    topic_name=None,
                    confidence=self._confidence(d0.score),
                    matched_aliases=d0.matched_aliases,
                    matched_keywords=d0.matched_keywords,
                    matched_references=d0.matched_references,
                    alternative_domains=[
                        CandidateMatch(
                            domain_id=d0.pack.id,
                            domain_name=d0.pack.name,
                            topic_id=d0.topic.id,
                            topic_name=d0.topic.name,
                            score=round(d0.score, 2),
                        ),
                        CandidateMatch(
                            domain_id=d1.pack.id,
                            domain_name=d1.pack.name,
                            topic_id=d1.topic.id,
                            topic_name=d1.topic.name,
                            score=round(d1.score, 2),
                        ),
                        *alternatives_domains[:2],
                    ],
                    alternative_topics=alternatives_topics,
                    resolution_status="ambiguous",
                    resolution_reason=(
                        f"Top domains {d0.pack.id} ({d0.score:.1f}) and "
                        f"{d1.pack.id} ({d1.score:.1f}) within ambiguity margin "
                        f"{margin}."
                    ),
                    query_language=lang,
                )

        if top.score < min_domain:
            return DomainResolution(
                resolution_status="unknown",
                confidence=self._confidence(top.score),
                alternative_domains=alternatives_domains,
                alternative_topics=alternatives_topics,
                resolution_reason=(
                    f"Best score {top.score:.1f} below domain minimum {min_domain}."
                ),
                query_language=lang,
            )

        if top.score < min_topic:
            # Domain known-ish but topic weak — use best topic only as soft hint in alts
            return DomainResolution(
                domain_id=top.pack.id,
                domain_name=top.pack.name,
                topic_id=None,
                topic_name=None,
                confidence=self._confidence(top.score),
                matched_aliases=top.matched_aliases,
                matched_keywords=top.matched_keywords,
                matched_references=top.matched_references,
                alternative_domains=alternatives_domains,
                alternative_topics=alternatives_topics,
                resolution_status="domain_only",
                resolution_reason=(
                    f"Domain {top.pack.id} matched but topic score {top.score:.1f} "
                    f"below topic minimum {min_topic}."
                ),
                query_language=lang,
            )

        # Within-domain ambiguity: two topics close — but a clear alias winner wins.
        same_domain = [s for s in scores if s.pack.id == top.pack.id]
        if len(same_domain) >= 2:
            t1 = same_domain[1]
            top_has_alias = bool(top.matched_aliases)
            t1_has_alias = bool(t1.matched_aliases)
            # Exact alias on top and none (or much weaker) on runner-up → resolve.
            clear_alias_winner = top_has_alias and (
                not t1_has_alias or (top.score - t1.score) >= 3.0
            )
            if (
                not clear_alias_winner
                and (top.score - t1.score) < margin * 0.5
                and t1.score >= min_topic * 0.85
            ):
                return DomainResolution(
                    domain_id=top.pack.id,
                    domain_name=top.pack.name,
                    topic_id=None,
                    topic_name=None,
                    confidence=self._confidence(top.score),
                    matched_aliases=top.matched_aliases,
                    matched_keywords=top.matched_keywords,
                    matched_references=top.matched_references,
                    alternative_domains=alternatives_domains,
                    alternative_topics=[
                        CandidateMatch(
                            domain_id=top.pack.id,
                            domain_name=top.pack.name,
                            topic_id=top.topic.id,
                            topic_name=top.topic.name,
                            score=round(top.score, 2),
                        ),
                        CandidateMatch(
                            domain_id=t1.pack.id,
                            domain_name=t1.pack.name,
                            topic_id=t1.topic.id,
                            topic_name=t1.topic.name,
                            score=round(t1.score, 2),
                        ),
                        *alternatives_topics[:3],
                    ],
                    resolution_status="domain_only",
                    resolution_reason=(
                        f"Domain {top.pack.id} clear but topics "
                        f"{top.topic.id}/{t1.topic.id} are close."
                    ),
                    query_language=lang,
                )

        return DomainResolution(
            domain_id=top.pack.id,
            domain_name=top.pack.name,
            topic_id=top.topic.id,
            topic_name=top.topic.name,
            confidence=self._confidence(top.score),
            matched_aliases=top.matched_aliases,
            matched_keywords=top.matched_keywords,
            matched_references=top.matched_references,
            alternative_domains=alternatives_domains,
            alternative_topics=[a for a in alternatives_topics if a.topic_id != top.topic.id],
            resolution_status="resolved",
            resolution_reason=(
                f"Selected {top.pack.id}/{top.topic.id} with heuristic score "
                f"{top.score:.1f}."
            ),
            query_language=lang,
        )

    def _confidence(self, score: float) -> float:
        # Map raw score roughly into 0–1 without claiming calibration.
        scale = float(settings.DOMAIN_RESOLVER_CONFIDENCE_SCALE)
        return round(max(0.0, min(1.0, score / scale)), 3)

    def _score_all(self, question: str, packs: list[DomainPack]) -> list[_TopicScore]:
        q = _norm(question)
        results: list[_TopicScore] = []
        w_alias = float(settings.DOMAIN_RESOLVER_WEIGHT_ALIAS)
        w_ref = float(settings.DOMAIN_RESOLVER_WEIGHT_REFERENCE)
        w_kw = float(settings.DOMAIN_RESOLVER_WEIGHT_KEYWORD)
        w_search = float(settings.DOMAIN_RESOLVER_WEIGHT_SEARCH_TERM)
        w_domain = float(settings.DOMAIN_RESOLVER_WEIGHT_DOMAIN)

        for pack in packs:
            domain_hit = False
            domain_matches: list[str] = []
            # Prefer multi-word / distinctive tags; skip bare domain ids like "audit"
            # that collide with topic phrases in other packs (e.g. "tax audit").
            tag_candidates: list[str] = []
            for tag in [pack.name, *pack.metadata.tags]:
                t = _norm(tag)
                if not t or t in _GENERIC_MATCH_STOPWORDS:
                    continue
                if " " in t or len(t) >= 8:
                    tag_candidates.append(tag)
            for tag in tag_candidates:
                if _contains_phrase(q, tag):
                    domain_hit = True
                    domain_matches.append(tag)

            for topic in pack.topics:
                if not topic.enabled:
                    continue
                ts = _TopicScore(pack=pack, topic=topic)
                alias_norms = {_norm(a) for a in topic.aliases}
                for alias in topic.aliases:
                    if _contains_phrase(q, alias):
                        an = _norm(alias)
                        # Multi-word / longer aliases are more specific.
                        length_bonus = min(12.0, max(0.0, (len(an) - 3) * 0.5))
                        if " " in an:
                            length_bonus += 6.0
                        ts.score += w_alias + length_bonus
                        ts.matched_aliases.append(alias)
                for ref in topic.legal_references:
                    for cue in _legal_cues(ref.identifier):
                        cue_n = _norm(cue)
                        # Do not re-score an alias as a "legal reference".
                        if cue_n in alias_norms or any(
                            cue_n == a or a in cue_n for a in alias_norms
                        ):
                            continue
                        if _contains_phrase(q, cue):
                            ts.score += w_ref
                            ts.matched_references.append(ref.identifier)
                            break
                for kw in topic.keywords:
                    if _contains_phrase(q, kw):
                        # Skip keywords already counted as aliases
                        if _norm(kw) in alias_norms:
                            continue
                        ts.score += w_kw
                        ts.matched_keywords.append(kw)
                for term in topic.retrieval_hints.search_terms:
                    # Prefer multi-word search-term presence; else non-generic fragments
                    term_n = _norm(term)
                    if " " in term_n and term_n in q:
                        ts.score += w_search * 1.5
                        ts.matched_keywords.append(term)
                        continue
                    for frag in re.findall(r"[a-z0-9][a-z0-9\-]{3,}", term_n):
                        if frag in _GENERIC_MATCH_STOPWORDS or frag in alias_norms:
                            continue
                        if any(frag == a or a in frag for a in alias_norms):
                            continue
                        if _contains_phrase(q, frag):
                            ts.score += w_search
                            ts.matched_keywords.append(frag)
                            break
                if domain_hit and ts.score > 0:
                    ts.score += w_domain
                    ts.matched_keywords.extend(domain_matches)

                if ts.score > 0:
                    # Prefer topics with multiple independent signal types
                    signal_types = sum(
                        [
                            bool(ts.matched_aliases),
                            bool(ts.matched_references),
                            bool(ts.matched_keywords),
                        ]
                    )
                    if signal_types >= 2:
                        ts.score += float(settings.DOMAIN_RESOLVER_MULTI_SIGNAL_BONUS)
                    results.append(ts)

        results.sort(key=lambda x: x.score, reverse=True)
        return results


def resolve_domain_topic(
    question: str,
    *,
    history: list[dict] | None = None,
    registry: DomainRegistry | None = None,
    conversation_label: str | None = None,
    conversation_confidence: str | None = None,
    antecedent_text: str | None = None,
) -> DomainResolution:
    """Module-level helper for tests and D4 orchestration."""
    return DomainTopicResolver(registry=registry).resolve(
        question,
        history=history,
        conversation_label=conversation_label,
        conversation_confidence=conversation_confidence,
        antecedent_text=antecedent_text,
    )
