"""Orchestrate routing, retrieval, calc, web search, and answer synthesis."""

from __future__ import annotations

import time

from app.chat.answer import (
    answer_conversational,
    answer_firm_documents,
    answer_from_web,
    answer_general_knowledge,
    answer_hybrid,
    answer_professional,
    answer_writing,
    web_search_unavailable_message,
)
from app.chat.calc import format_calculation_answer, try_calculate
from app.chat.router import (
    ROUTE_CALCULATION,
    ROUTE_CONVERSATIONAL,
    ROUTE_FIRM,
    ROUTE_GENERAL,
    ROUTE_HYBRID,
    ROUTE_PROFESSIONAL,
    ROUTE_WEB,
    ROUTE_WRITING,
    classify_query,
    privacy_safe_search_query,
)
from app.chat.tokens import (
    UsageAccumulator,
    budget_hit_texts,
    budget_web_results,
    filter_hits_by_score,
    normalize_history,
)
from app.chat.web_search import SearchUnavailableError, search_available, web_search
from app.chat.language import detect_language, translate_query_to_english
from app.core.config import settings
from app.ingest.retrieve import get_last_retrieval_debug, search_chunks


def answer_question(
    question: str,
    *,
    limit: int = 3,
    history: list[dict] | None = None,
    debug: bool = False,
) -> dict:
    """Full hybrid chat pipeline. Does not write to PostgreSQL or Qdrant."""
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")

    started = time.perf_counter()
    usage = UsageAccumulator()
    hist = normalize_history(history)
    route = classify_query(cleaned)
    query_lang = detect_language(cleaned)
    embed_query = cleaned
    if settings.QUERY_TRANSLATE_ENABLED and query_lang in {"hi", "hinglish"}:
        embed_query = translate_query_to_english(cleaned, usage=usage)

    hits: list[dict] = []
    web_results: list[dict] = []
    search_error: str | None = None
    calculation_details = None
    warnings: list[str] = []

    # Deterministic calc takes priority when routed (or strong calc heuristic).
    if route == ROUTE_CALCULATION:
        calculation_details = try_calculate(cleaned)
        if calculation_details and calculation_details.get("ok"):
            result = {
                "answer": format_calculation_answer(calculation_details),
                "grounded": False,
                "model": "deterministic_calc",
                "sources": [],
                "web_sources": [],
                "answer_type": "calculated",
                "answer_source": "calculated",
                "confidence": "high",
                "warnings": calculation_details.get("warnings") or [],
                "calculation_details": calculation_details,
            }
            return _finalize(
                result,
                route=route,
                hits=[],
                usage=usage,
                started=started,
                retrieval_skipped=True,
            )
        # Fall through to professional explanation if parse failed.
        warnings.append(
            "Could not parse a deterministic calculation; explaining instead."
        )
        result = answer_professional(
            cleaned, history=hist, usage=usage
        )
        result.setdefault("warnings", [])
        result["warnings"] = list(result["warnings"]) + warnings
        return _finalize(
            result,
            route=route,
            hits=[],
            usage=usage,
            started=started,
            retrieval_skipped=True,
        )

    if route in {ROUTE_FIRM, ROUTE_HYBRID}:
        raw_hits = search_chunks(
            cleaned, limit=limit, embed_query=embed_query
        )
        scored = filter_hits_by_score(raw_hits)
        if not scored and raw_hits:
            warnings.append(
                "Retrieved chunks were below the relevance score floor; "
                "treated as insufficient firm evidence."
            )
        hits = budget_hit_texts(scored)

    if route in {ROUTE_WEB, ROUTE_HYBRID}:
        if search_available():
            try:
                safe_query = privacy_safe_search_query(cleaned)
                web_results = budget_web_results(
                    web_search(safe_query, max_results=5)
                )
            except SearchUnavailableError as exc:
                search_error = str(exc)
                web_results = []
        else:
            search_error = "not_configured"

    if route == ROUTE_CONVERSATIONAL:
        result = answer_conversational(
            cleaned, history=hist, usage=usage
        )
    elif route == ROUTE_GENERAL:
        result = answer_general_knowledge(
            cleaned, history=hist, usage=usage
        )
    elif route == ROUTE_PROFESSIONAL:
        result = answer_professional(
            cleaned, history=hist, usage=usage
        )
    elif route == ROUTE_WRITING:
        result = answer_writing(cleaned, history=hist, usage=usage)
    elif route == ROUTE_FIRM:
        if not hits:
            result = {
                "answer": (
                    "I do not know from the indexed firm documents. "
                    "No sufficiently relevant chunks were retrieved."
                ),
                "grounded": False,
                "model": "n/a",
                "sources": [],
                "web_sources": [],
                "answer_type": "insufficient_evidence",
                "answer_source": "insufficient_evidence",
                "confidence": "low",
                "warnings": warnings,
            }
        else:
            result = answer_firm_documents(
                cleaned, hits, history=hist, usage=usage
            )
    elif route == ROUTE_WEB:
        if search_error:
            result = web_search_unavailable_message(
                cleaned, history=hist, usage=usage
            )
            if search_error != "not_configured":
                result["answer"] = (
                    f"Live web search failed ({search_error}). "
                    "I will not invent browsing results.\n\n"
                    + result["answer"]
                )
        else:
            result = answer_from_web(
                cleaned, web_results, history=hist, usage=usage
            )
    elif route == ROUTE_HYBRID:
        if search_error == "not_configured":
            firm = (
                answer_firm_documents(
                    cleaned, hits, history=hist, usage=usage
                )
                if hits
                else {
                    "answer": "No sufficiently relevant firm chunks were retrieved.",
                    "grounded": False,
                    "model": "n/a",
                    "sources": [],
                    "web_sources": [],
                    "answer_type": "hybrid",
                    "answer_source": "hybrid",
                }
            )
            # Preserve firm grounded=true when indexed evidence supports the
            # answer; web unavailability must not clear firm grounding.
            result = {
                **firm,
                "answer": (
                    "Live web search is not configured, so current public "
                    "updates could not be verified. Firm-document findings "
                    "follow.\n\n"
                    + firm["answer"]
                ),
                "answer_type": "hybrid",
                "answer_source": "hybrid",
                "web_sources": [],
                "grounded": bool(firm.get("grounded")),
            }
        else:
            result = answer_hybrid(
                cleaned, hits, web_results, history=hist, usage=usage
            )
            if search_error:
                result["answer"] = (
                    f"Note: live web search had an error ({search_error}).\n\n"
                    + result["answer"]
                )
    else:
        result = answer_general_knowledge(
            cleaned, history=hist, usage=usage
        )

    if warnings:
        result.setdefault("warnings", [])
        result["warnings"] = list(result.get("warnings") or []) + warnings

    debug_payload = None
    if debug or settings.RETRIEVAL_DEBUG_ENABLED:
        debug_payload = {
            "query_language": query_lang,
            "embed_query": embed_query,
            "retrieval": get_last_retrieval_debug(),
            "route": route,
        }

    return _finalize(
        result,
        route=route,
        hits=hits,
        usage=usage,
        started=started,
        debug=debug_payload,
        retrieval_skipped=route
        in {
            ROUTE_CONVERSATIONAL,
            ROUTE_GENERAL,
            ROUTE_PROFESSIONAL,
            ROUTE_WRITING,
            ROUTE_CALCULATION,
        },
        web_results=web_results,
    )


def preview_retrieval(question: str, *, limit: int = 3) -> dict:
    """Dry-run retrieval preview with routing metadata (no LLM answer)."""
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")

    route = classify_query(cleaned, use_llm=False)
    query_lang = detect_language(cleaned)
    embed_query = cleaned
    if settings.QUERY_TRANSLATE_ENABLED and query_lang in {"hi", "hinglish"}:
        embed_query = translate_query_to_english(cleaned)
    hits: list[dict] = []
    if route in {ROUTE_FIRM, ROUTE_HYBRID}:
        hits = filter_hits_by_score(
            search_chunks(cleaned, limit=limit, embed_query=embed_query)
        )

    return {
        "route": route,
        "question": cleaned,
        "hit_count": len(hits),
        "hits": hits,
        "search_configured": search_available(),
        "query_language": query_lang,
        "embed_query": embed_query,
        "retrieval_debug": get_last_retrieval_debug(),
    }


def _finalize(
    result: dict,
    *,
    route: str,
    hits: list[dict],
    usage: UsageAccumulator,
    started: float,
    retrieval_skipped: bool,
    web_results: list[dict] | None = None,
    debug: dict | None = None,
) -> dict:
    latency_ms = int((time.perf_counter() - started) * 1000)
    out = {
        **result,
        "route": route,
        "hits": hits,
        "hit_count": len(hits),
        "web_sources": result.get("web_sources")
        if result.get("web_sources") is not None
        else (web_results or []),
        "usage": usage.as_dict(),
        "latency_ms": latency_ms,
        "retrieval_skipped": retrieval_skipped,
    }
    if debug is not None:
        out["debug"] = debug
    out.setdefault("answer_source", out.get("answer_type", ROUTE_GENERAL))
    out.setdefault("answer_type", out["answer_source"])
    out.setdefault("warnings", out.get("warnings") or [])
    out.setdefault("confidence", out.get("confidence"))
    return out
