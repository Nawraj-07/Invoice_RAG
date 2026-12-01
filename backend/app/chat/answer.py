"""Answer generation for firm, general, professional, web, and hybrid routes."""

from __future__ import annotations

import re

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,  # patched by unit tests as app.chat.answer.OpenAI
    RateLimitError,
)

from app.chat.answer_quality import (
    classify_source_label,
    completeness_issues,
    dedupe_source_banners,
    is_thin_or_header_only,
    strip_invalid_source_footer,
)
from app.chat.citations import (
    allowed_path_basenames,
    citation_prompt_addon,
    sources_from_answer_and_hits,
    validate_claim_citations,
)
from app.chat.language import detect_language
from app.chat.legal_verifier import apply_legal_verifier, threshold_prompt_block
from app.chat.topic_checklists import (
    checklist_prompt_addon,
    first_auditor_mandatory_facts,
    itc_mandatory_facts,
    tax_audit_mandatory_facts,
)
from app.chat.tokens import UsageAccumulator
from app.core.config import settings

_ABSTENTION = {
    "en": "I do not know from the indexed firm documents.",
    "hi": "मुझे अनुक्रमित फर्म दस्तावेज़ों से यह जानकारी नहीं मिली।",
    "hinglish": "Indexed firm documents mein yeh information nahi mili.",
}

_INSUFFICIENT_FIRM_MARKERS = (
    "do not know from the indexed firm documents",
    "don't know from the indexed firm documents",
    "not know from the indexed firm documents",
    "not found in the indexed firm",
    "not present in the indexed firm",
    "no relevant information in the provided context",
    "context is irrelevant or insufficient",
    "provided context does not contain",
    "context does not contain enough",
    "not enough information in the provided context",
    "cannot answer from the provided context",
    "cannot determine from the provided context",
    # Soft refusals that still mention firm docs must not be grounded=true.
    "do not have access",
    "don't have access",
    "do not have any information",
    "don't have any information",
    "documents provided do not contain",
    "indexed firm documents do not contain",
    "not contain that information",
    "no information regarding",
    "cannot find that in the indexed",
    "not available in the indexed",
)

_CA_STYLE = (
    "You are a professional Chartered Accountant assistant for Indian practice. "
    "Be clear, patient, and precise. Match the user's language "
    "(English, Hindi, or Hinglish). Tolerate informal phrasing and spelling. "
    "Preserve technical terms (GST, TDS, Ind AS, section numbers) when useful. "
    "Never invent section numbers, case laws, circulars, notifications, or "
    "deadlines. Prefer Indian jurisdiction when the question is about Indian "
    "compliance. Distinguish legislation vs rules vs notifications vs "
    "interpretation. State assumptions and missing facts that could change "
    "the answer. Keep answers proportional to the question — short for simple "
    "asks, structured for technical asks. Do not be robotic or defensive."
)


def answer_from_chunks(question: str, hits: list[dict]) -> dict:
    """Compatibility wrapper: firm answer when hits exist, else general."""
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")
    if not hits:
        return answer_general_knowledge(cleaned)
    return answer_firm_documents(cleaned, hits)


def answer_conversational(
    question: str,
    *,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
) -> dict:
    """Short polite replies for greetings and meta chat — no RAG."""
    cleaned = question.strip()
    lower = cleaned.lower()
    if _is_hello(lower):
        text = (
            "Hello — I'm your CA / accounting assistant. "
            "I can help with firm documents, GST/tax/accounting questions, "
            "calculations, and general queries. What would you like to do?"
        )
        return _meta(
            text,
            source="conversational",
            grounded=False,
            model=settings.CHAT_MODEL_SIMPLE,
            confidence="high",
        )
    if "thank" in lower:
        return _meta(
            "You're welcome. Happy to help with the next question.",
            source="conversational",
            grounded=False,
            model=settings.CHAT_MODEL_SIMPLE,
            confidence="high",
        )
    if "what can you do" in lower or "who are you" in lower:
        return _meta(
            "I can: (1) answer from your indexed firm PDFs with citations, "
            "(2) explain accounting/tax/company-law concepts, "
            "(3) run straightforward calculations (GST, TDS %, EMI, etc.), "
            "(4) research current public updates when web search is configured, "
            "and (5) help with drafting. Ask in English or Hinglish.",
            source="conversational",
            grounded=False,
            model=settings.CHAT_MODEL_SIMPLE,
            confidence="high",
        )

    answer = _chat_completion(
        system=(
            _CA_STYLE
            + " This is a short conversational turn. Reply briefly and "
            "professionally in 1–3 sentences. Do not invent firm facts."
        ),
        user=cleaned,
        history=history,
        model=settings.CHAT_MODEL_SIMPLE,
        usage=usage,
        max_tokens=180,
    )
    return _meta(
        answer,
        source="conversational",
        grounded=False,
        model=settings.CHAT_MODEL_SIMPLE,
        confidence="high",
    )


_GK_BANNER = (
    "**General Knowledge** (not from firm documents; needs CA "
    "verification for current law):\n\n"
)


def _ensure_single_gk_banner(answer: str) -> str:
    """Prepend one GK banner; strip duplicate General Knowledge headers."""
    text = (answer or "").strip()
    # Remove repeated banners / near-duplicate headers.
    pattern = re.compile(
        r"(?i)^\s*\*\*general knowledge\*\*[^\n]*\n+",
    )
    while pattern.match(text):
        text = pattern.sub("", text, count=1).strip()
    return _GK_BANNER + text


def abstention_message(question: str) -> str:
    lang = detect_language(question)
    if settings.REPLY_LANGUAGE_MATCH_ENABLED:
        return _ABSTENTION.get(lang, _ABSTENTION["en"])
    return _ABSTENTION["en"]


def _domain_extras(domain_prompt_addon: str | None) -> str:
    text = (domain_prompt_addon or "").strip()
    return f"\n{text}" if text else ""


def answer_firm_documents(
    question: str,
    hits: list[dict],
    *,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
    domain_prompt_addon: str | None = None,
) -> dict:
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")

    sources = _firm_sources(hits)
    if not hits:
        return _insufficient_response(
            abstention_message(cleaned),
            sources=[],
        )

    if not settings.OPENAI_API_KEY:
        raise ValueError(
            "OPENAI_API_KEY is missing. Set it in the project .env file."
        )

    lang = detect_language(cleaned)
    lang_line = ""
    if settings.REPLY_LANGUAGE_MATCH_ENABLED:
        lang_line = (
            f" Reply in the user's language/register ({lang}): "
            "Hindi Devanagari for hi, Hinglish Latin for hinglish, "
            "English for en — including any abstention."
        )

    extras = ""
    if settings.CLAIM_CITATIONS_ENABLED:
        extras += citation_prompt_addon()
    if settings.THRESHOLD_INJECT_ENABLED:
        extras += "\n" + threshold_prompt_block()
    if settings.TOPIC_CHECKLISTS_ENABLED:
        extras += checklist_prompt_addon(
            cleaned, enabled=True
        )
    extras += _domain_extras(domain_prompt_addon)

    context = _format_firm_context(hits)
    answer = _chat_completion(
        system=(
            _CA_STYLE
            + " Use ONLY the provided firm document context for firm-specific "
            "facts. Never invent firm policies, section numbers, or citations "
            "that are not in the context. "
            "If context is irrelevant or insufficient for part of the question, "
            "answer the supported parts and explicitly list what could not be "
            "verified — do not fill gaps with invented law or firm policy. "
            "Prefer statute/rules/guidance_note context over sample invoices "
            "for legal mandatory-field questions. "
            "Write for a busy professional reader:\n"
            "1) Start with a one-sentence direct answer to the actual question.\n"
            "2) Explain reasoning with short bullets; never leave empty headings "
            "or empty bullets.\n"
            "3) Answer every sub-question; if comparison is asked, cover each "
            "subject (table only if it adds clarity).\n"
            "4) Distinguish facts vs assumptions vs recommendations.\n"
            "5) Cite supporting evidence near claims as "
            "(relative_path.pdf, p.N) using ONLY context paths/pages.\n"
            "6) End with **Source:** filename, page — only for docs that "
            "actually support the answer.\n"
            "Do not cite a retrieved document merely because it appeared in "
            "context if it does not support the claim."
            + lang_line
            + extras
        ),
        user=f"Context:\n{context}\n\nQuestion: {cleaned}",
        history=history,
        model=settings.CHAT_MODEL,
        usage=usage,
    )
    if _is_insufficient_firm_answer(answer):
        return _insufficient_response(answer, sources=[])

    answer, legal_warnings = apply_legal_verifier(
        answer,
        retrieved_texts=[h.get("text") or "" for h in hits],
        question=cleaned,
        enabled=settings.LEGAL_VERIFIER_ENABLED,
    )
    if legal_warnings and _is_insufficient_firm_answer(answer):
        return _insufficient_response(
            answer,
            sources=[],
            warnings=legal_warnings,
        )

    cite_warnings: list[str] = []
    firm_supported = bool(hits)
    if settings.CLAIM_CITATIONS_ENABLED:
        answer, cite_warnings, firm_supported = validate_claim_citations(
            answer,
            hits,
            enabled=True,
            drop_uncited_bullets=False,
        )

    answer = strip_invalid_source_footer(
        answer, allowed_path_basenames(hits)
    )

    quality_warnings: list[str] = []
    if (
        settings.ANSWER_QUALITY_VALIDATION_ENABLED
        and is_thin_or_header_only(answer)
    ):
        quality_warnings.append("thin_or_empty_structure")
        return _insufficient_response(
            abstention_message(cleaned)
            + " Retrieved material did not yield a complete, citeable answer.",
            sources=[],
            warnings=[*legal_warnings, *cite_warnings, *quality_warnings],
        )

    cited_sources = sources_from_answer_and_hits(answer, hits)
    if not cited_sources:
        # Hits existed but answer did not actually use them → not grounded.
        firm_supported = False

    source_label, grounded = classify_source_label(
        route_source="firm_documents",
        grounded=True,
        answer=answer,
        has_firm_hits=bool(hits),
        has_web=False,
        firm_claims_supported=firm_supported and bool(cited_sources),
    )
    if settings.ANSWER_QUALITY_VALIDATION_ENABLED:
        quality_warnings.extend(
            completeness_issues(
                answer,
                question=cleaned,
                source_label=source_label,
                firm_claims_supported=firm_supported and bool(cited_sources),
            )
        )
        hard = {
            "empty_answer",
            "thin_or_empty_structure",
            "empty_headings",
            "firm_label_without_support",
        }
        if hard.intersection(quality_warnings) and source_label != "insufficient_evidence":
            return _insufficient_response(
                abstention_message(cleaned)
                + " Completeness validation failed before return.",
                sources=[],
                warnings=[*legal_warnings, *cite_warnings, *quality_warnings],
            )
    if source_label == "insufficient_evidence":
        return _insufficient_response(
            answer if _is_insufficient_firm_answer(answer) else abstention_message(cleaned),
            sources=[],
            warnings=[*legal_warnings, *cite_warnings, *quality_warnings],
        )

    top = float(hits[0].get("score") or 0)
    return _meta(
        answer,
        source=source_label,
        grounded=grounded,
        model=settings.CHAT_MODEL,
        sources=cited_sources if grounded else [],
        confidence=(
            "high"
            if grounded and top >= 0.6
            else ("low" if not grounded else "medium")
        ),
        warnings=[*legal_warnings, *cite_warnings, *quality_warnings],
    )


def answer_general_knowledge(
    question: str,
    *,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
    domain_prompt_addon: str | None = None,
) -> dict:
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")

    if not settings.OPENAI_API_KEY:
        return _meta(
            "I do not have enough information to answer that question "
            "right now (OpenAI API key is not configured).",
            source="general_knowledge",
            grounded=False,
            model=settings.CHAT_MODEL,
        )

    lang = detect_language(cleaned)
    lang_line = ""
    if settings.REPLY_LANGUAGE_MATCH_ENABLED:
        lang_line = f" Reply in the user's language/register ({lang})."
    extras = ""
    if settings.THRESHOLD_INJECT_ENABLED:
        extras += "\n" + threshold_prompt_block()
    if settings.TOPIC_CHECKLISTS_ENABLED:
        extras += checklist_prompt_addon(cleaned, enabled=True)
    extras += _domain_extras(domain_prompt_addon)

    answer = _chat_completion(
        system=(
            _CA_STYLE
            + " Answer from general knowledge. This is NOT from firm documents "
            "and NOT from a live internet search — say so briefly when useful. "
            "Do not invent citations or URLs. For private firm/client facts, "
            "say you do not know. "
            "Never invent Act section numbers. CGST Act sections are only "
            "within 1–174; if unsure that a section exists, say so. "
            "For audit/tax thresholds, state the Act name and year "
            "(Income-tax Act, 1961 unless context says otherwise)."
            + lang_line
            + extras
        ),
        user=cleaned,
        history=history,
        model=settings.CHAT_MODEL_SIMPLE,
        usage=usage,
    )
    answer, legal_warnings = apply_legal_verifier(
        answer,
        retrieved_texts=[],
        question=cleaned,
        enabled=settings.LEGAL_VERIFIER_ENABLED,
        mode="advisory",
    )
    return _meta(
        answer,
        source="general_knowledge",
        grounded=False,
        model=settings.CHAT_MODEL_SIMPLE,
        confidence="medium",
        warnings=legal_warnings,
    )


def answer_professional(
    question: str,
    *,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
    domain_prompt_addon: str | None = None,
) -> dict:
    """CA / tax / accounting concepts without claiming firm grounding."""
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")
    if not settings.OPENAI_API_KEY:
        raise ValueError(
            "OPENAI_API_KEY is missing. Set it in the project .env file."
        )

    lang = detect_language(cleaned)
    lang_line = ""
    if settings.REPLY_LANGUAGE_MATCH_ENABLED:
        lang_line = f" Reply in the user's language/register ({lang})."
    extras = ""
    if settings.THRESHOLD_INJECT_ENABLED:
        extras += "\n" + threshold_prompt_block()
    if settings.TOPIC_CHECKLISTS_ENABLED:
        extras += checklist_prompt_addon(cleaned, enabled=True)
    extras += _domain_extras(domain_prompt_addon)

    user_payload = cleaned
    scrub_itc = False
    if re.search(
        r"\b(first\s+(statutory\s+)?auditor|section\s*139|"
        r"वैधानिक\s+लेखा\s+परीक्षक)\b",
        cleaned,
        re.I,
    ):
        facts = first_auditor_mandatory_facts()
        extras += "\n" + facts
        user_payload = (
            cleaned
            + "\n\nUse these workflow themes (verify current Act text):\n"
            + facts
        )
    elif re.search(r"\b(44ab|44ad|44ada|tax\s+audit|presumptive)\b", cleaned, re.I):
        facts = tax_audit_mandatory_facts()
        extras += "\n" + facts
        user_payload = (
            cleaned
            + "\n\nCover these themes (verify current law for the FY/AY):\n"
            + facts
        )
    elif re.search(
        r"\b(itc|input\s+tax\s+credit|section\s*16|gstr[\s-]*2b|rule\s*37|"
        r"180[\s-]?day|blocked\s+credit)\b",
        cleaned,
        re.I,
    ):
        scrub_itc = True
        facts = itc_mandatory_facts()
        extras += "\n" + facts
        user_payload = (
            cleaned
            + "\n\nCover these ITC themes (verify current law for the FY):\n"
            + facts
        )

    answer = _chat_completion(
        system=(
            _CA_STYLE
            + " This is a professional accounting/tax/law explanation from "
            "general trained knowledge, not firm documents and not live "
            "verified research. Prefer Indian law when relevant. "
            "For complex questions use: Direct answer; Explanation; Relevant "
            "provisions (if applicable); Practical verification checklist; "
            "Firm-document evidence only if actually retrieved and supporting; "
            "Limitations. Skip this skeleton for simple yes/no or arithmetic. "
            "Never invent Act section numbers or firm PDF page cites. "
            "CGST Act section numbers in the local registry run 1–174 only — "
            "registry range alone is not full authoritative verification. "
            "For tax audit answers, ask for or assume FY/AY explicitly. "
            "Do not present outdated thresholds as confirmed current law. "
            "If current notification verification is unavailable, say so. "
            "Never answer only with firm-document refusal when the user asks "
            "for statutory conditions or general recommendations — give labeled "
            "general knowledge instead."
            + lang_line
            + extras
        ),
        user=user_payload,
        history=history,
        model=settings.CHAT_MODEL_COMPLEX,
        usage=usage,
    )
    answer, legal_warnings = apply_legal_verifier(
        answer,
        retrieved_texts=[],
        question=cleaned,
        enabled=settings.LEGAL_VERIFIER_ENABLED,
        mode="advisory",
    )
    if scrub_itc:
        answer = _scrub_itc_section36_slip(answer)
    answer = dedupe_source_banners(_ensure_single_gk_banner(answer))
    return _meta(
        answer,
        source="general_knowledge",
        grounded=False,
        model=settings.CHAT_MODEL_COMPLEX,
        confidence="medium",
        warnings=[
            *legal_warnings,
            "Professional explanation from model knowledge — not live-verified "
            "statutory research unless web sources are attached.",
        ],
    )


def _scrub_itc_section36_slip(answer: str) -> str:
    """Correct common model slip: Section 36 used for ITC documentary rules."""
    text = answer or ""
    # Only rewrite when Section 36 is tied to documents / ITC / GSTR claims.
    pattern = re.compile(
        r"(?i)\bsection\s*36\b(?=[^\n.]{0,100}?"
        r"(?:document|invoice|debit\s*note|itc|input\s+tax|gstr|claim))",
    )
    return pattern.sub("Rule 36", text)


def answer_writing(
    question: str,
    *,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
) -> dict:
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")
    answer = _chat_completion(
        system=(
            _CA_STYLE
            + " Help draft clear professional text (email, note, summary). "
            "Do not invent firm facts, figures, or citations. Keep tone "
            "suitable for a CA firm."
        ),
        user=cleaned,
        history=history,
        model=settings.CHAT_MODEL_SIMPLE,
        usage=usage,
    )
    return _meta(
        answer,
        source="general_knowledge",
        grounded=False,
        model=settings.CHAT_MODEL_SIMPLE,
        confidence="medium",
    )


def answer_from_web(
    question: str,
    web_results: list[dict],
    *,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
) -> dict:
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")

    if not web_results:
        return _meta(
            "Live web search returned no usable results for this question. "
            "I cannot invent URLs or citations.",
            source="web",
            grounded=False,
            model=settings.CHAT_MODEL,
            confidence="low",
        )

    if not settings.OPENAI_API_KEY:
        raise ValueError(
            "OPENAI_API_KEY is missing. Set it in the project .env file."
        )

    context = _format_web_context(web_results)
    answer = _chat_completion(
        system=(
            _CA_STYLE
            + " Use ONLY the provided web search results. Prefer official "
            "Indian sources (Income Tax, GST, CBIC, MCA, RBI, SEBI, ICAI, "
            "e-Gazette). Include markdown links to provided URLs and dates "
            "when available. Never invent URLs. State this is internet "
            "research, not firm-document evidence. Note effective-date "
            "uncertainty when unclear."
        ),
        user=f"Web results:\n{context}\n\nQuestion: {cleaned}",
        history=history,
        model=settings.CHAT_MODEL_COMPLEX,
        usage=usage,
    )
    return _meta(
        answer,
        source="web",
        grounded=False,
        model=settings.CHAT_MODEL_COMPLEX,
        web_sources=web_results,
        confidence="medium",
    )


def answer_hybrid(
    question: str,
    hits: list[dict],
    web_results: list[dict],
    *,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
    domain_prompt_addon: str | None = None,
) -> dict:
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")

    sources = _firm_sources(hits)
    if not hits and not web_results:
        return _insufficient_response(
            "I could not find enough firm-document or web evidence "
            "to answer that question.",
            sources=[],
        )

    if not settings.OPENAI_API_KEY:
        raise ValueError(
            "OPENAI_API_KEY is missing. Set it in the project .env file."
        )

    firm_context = _format_firm_context(hits) if hits else "(none)"
    web_context = _format_web_context(web_results) if web_results else "(none)"
    answer = _chat_completion(
        system=(
            _CA_STYLE
            + " Hybrid answer. Use sections:\n"
            "1) Public / internet research\n"
            "2) Firm document evidence\n"
            "Never claim internet data verifies private firm records. "
            "Cite only provided paths/pages/URLs. If one side is missing, say so."
            + _domain_extras(domain_prompt_addon)
        ),
        user=(
            f"Firm document context:\n{firm_context}\n\n"
            f"Web results:\n{web_context}\n\n"
            f"Question: {cleaned}"
        ),
        history=history,
        model=settings.CHAT_MODEL_COMPLEX,
        usage=usage,
    )
    answer, legal_warnings = apply_legal_verifier(
        answer,
        retrieved_texts=[h.get("text") or "" for h in hits],
        question=cleaned,
        enabled=settings.LEGAL_VERIFIER_ENABLED,
    )
    firm_supported = False
    cite_warnings: list[str] = []
    if hits and settings.CLAIM_CITATIONS_ENABLED:
        answer, cite_warnings, firm_supported = validate_claim_citations(
            answer, hits, enabled=True, drop_uncited_bullets=False
        )
    cited_sources = sources_from_answer_and_hits(answer, hits) if hits else []
    source_label, grounded = classify_source_label(
        route_source="hybrid",
        grounded=False,
        answer=answer,
        has_firm_hits=bool(hits),
        has_web=bool(web_results),
        firm_claims_supported=firm_supported and bool(cited_sources),
    )
    return _meta(
        answer,
        source=source_label,
        grounded=grounded,
        model=settings.CHAT_MODEL_COMPLEX,
        sources=cited_sources if grounded or source_label == "mixed" else [],
        web_sources=web_results,
        confidence="medium",
        firm_evidence_present=bool(hits),
        web_evidence_present=bool(web_results),
        warnings=[*legal_warnings, *cite_warnings],
    )


def web_search_unavailable_message(
    question: str,
    *,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
) -> dict:
    cleaned = question.strip()
    general = answer_professional(
        "Explain any timeless background for this topic, and clearly say "
        "that live internet search is unavailable so current amendments, "
        "notifications, or news cannot be verified right now.\n\n"
        f"Topic/question: {cleaned}",
        history=history,
        usage=usage,
    )
    general["answer"] = (
        "Live web search is not configured on this server "
        "(set SEARCH_PROVIDER=tavily and TAVILY_API_KEY). "
        "I will not pretend to have browsed the internet.\n\n"
        + general["answer"]
    )
    general["answer_type"] = "web"
    general["answer_source"] = "web"
    general["web_sources"] = []
    general["grounded"] = False
    return general


def _is_hello(lower: str) -> bool:
    return bool(
        re.match(
            r"^(hi+|hello+|hey+|good\s*(morning|evening|afternoon))\b",
            lower,
        )
    )


def _insufficient_response(
    answer: str,
    *,
    sources: list[dict],
    warnings: list[str] | None = None,
) -> dict:
    return _meta(
        answer,
        source="insufficient_evidence",
        grounded=False,
        model=settings.CHAT_MODEL,
        sources=sources,
        confidence="low",
        warnings=warnings or [],
    )


def _meta(
    answer: str,
    *,
    source: str,
    grounded: bool,
    model: str,
    sources: list | None = None,
    web_sources: list | None = None,
    confidence: str | None = None,
    warnings: list[str] | None = None,
    **extra,
) -> dict:
    payload = {
        "answer": answer,
        "grounded": grounded,
        "model": model,
        "sources": sources or [],
        "web_sources": web_sources or [],
        "answer_type": source,
        "answer_source": source,
        "confidence": confidence,
        "warnings": warnings or [],
    }
    payload.update(extra)
    return payload


def _firm_sources(hits: list[dict]) -> list[dict]:
    return [
        {
            "document_id": hit.get("document_id"),
            "relative_path": hit.get("relative_path"),
            "page_number": hit.get("page_number"),
            "chunk_id": hit.get("chunk_id"),
            "score": hit.get("score"),
        }
        for hit in hits
    ]


def _format_firm_context(hits: list[dict]) -> str:
    blocks = []
    for index, hit in enumerate(hits, start=1):
        path = hit.get("relative_path") or "unknown"
        page = hit.get("page_number")
        doc_id = hit.get("document_id")
        text = hit.get("text") or ""
        blocks.append(
            f"[{index}] document_id={doc_id} path={path} page={page}\n{text}"
        )
    return "\n\n".join(blocks)


def _format_web_context(web_results: list[dict]) -> str:
    blocks = []
    for index, item in enumerate(web_results, start=1):
        blocks.append(
            f"[{index}] title={item.get('title')}\n"
            f"url={item.get('url')}\n"
            f"domain={item.get('domain')}\n"
            f"published={item.get('published_date')}\n"
            f"snippet={item.get('snippet')}"
        )
    return "\n\n".join(blocks)


def _is_insufficient_firm_answer(answer: str) -> bool:
    lowered = answer.lower().strip()
    if any(marker in lowered for marker in _INSUFFICIENT_FIRM_MARKERS):
        return True
    # Soft refusals often paraphrase ("do not know the content … from the
    # indexed firm documents") without an exact canned marker string.
    denies = any(
        phrase in lowered
        for phrase in (
            "do not know",
            "don't know",
            "do not have",
            "don't have",
            "cannot find",
            "could not find",
            "no information",
            "not reference",
            "does not reference",
            "do not reference",
            "do not contain",
            "does not contain",
            "there is no",
            "there are no",
            "not present in",
            "not found in",
            "no such",
        )
    )
    scoped = any(
        phrase in lowered
        for phrase in (
            "indexed firm",
            "provided context",
            "provided documents",
            "provided files",
            "firm documents",
            "document context",
            "indexed documents",
        )
    )
    return denies and scoped


def _chat_completion(
    *,
    system: str,
    user: str,
    history: list[dict] | None = None,
    model: str,
    usage: UsageAccumulator | None = None,
    max_tokens: int | None = None,
) -> str:
    messages: list[dict] = [{"role": "system", "content": system}]
    for turn in history or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user})

    import time as _time

    try:
        retries = max(0, int(settings.OPENAI_MAX_RETRIES))
    except (TypeError, ValueError):
        retries = 1
    try:
        backoff = float(settings.OPENAI_RETRY_BACKOFF_SECONDS)
    except (TypeError, ValueError):
        backoff = 0.6
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        if attempt:
            _time.sleep(backoff * attempt)
        try:
            # Construct via module OpenAI so existing unit tests can patch it.
            # Embed/router/translate paths use the shared client singleton.
            client = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=120.0)
            kwargs: dict = {
                "model": model,
                "messages": messages,
                "temperature": 0,
            }
            if max_tokens is not None:
                kwargs["max_tokens"] = max_tokens
            response = client.chat.completions.create(**kwargs)
            if usage is not None:
                usage.add_from_response(response, model=model, kind="answer")
            answer = (response.choices[0].message.content or "").strip()
            if not answer:
                raise ValueError("Chat model returned an empty answer.")
            return answer
        except (
            AuthenticationError,
            RateLimitError,
            APIConnectionError,
            APITimeoutError,
            APIError,
            ValueError,
        ) as exc:
            last_exc = exc
            if isinstance(exc, AuthenticationError):
                break
            continue
    if last_exc is not None:
        # Use module-level openai exception types only — a local re-import here
        # makes AuthenticationError an unbound local in the except above (P4).
        try:
            from app.core.openai_errors import format_openai_failure

            if isinstance(
                last_exc, (RateLimitError, AuthenticationError, APIError)
            ):
                raise ValueError(
                    format_openai_failure("chat.completions.create", last_exc)
                ) from last_exc
        except ValueError:
            raise
        except Exception:
            pass
    raise ValueError(f"Chat model request failed: {last_exc}") from last_exc
