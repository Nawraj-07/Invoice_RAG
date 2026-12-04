"""Orchestrate routing, retrieval, calc, web search, and answer synthesis."""

from __future__ import annotations

import re
import time

from app.chat.answer import (
    abstention_message,
    answer_conversational,
    answer_firm_documents,
    answer_from_web,
    answer_general_knowledge,
    answer_hybrid,
    answer_professional,
    answer_writing,
    web_search_unavailable_message,
)
from app.chat.answer_quality import dedupe_source_banners
from app.chat.calc import format_calculation_answer, try_calculate
from app.chat.calc_context import has_calc_override_cues, try_contextual_calculate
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
    is_banking_audit_topic,
    is_firm_mandatory_phrase,
    is_itc_topic,
    privacy_safe_search_query,
    rewrite_embed_query_for_topic,
)
from app.chat.followup import (
    clarification_message,
    compose_retrieval_query,
    should_clarify,
)
from app.chat.legal_ref_clarify import (
    legal_clarification_response,
    resolve_legal_reference,
)
from app.chat.memory import summarize_history_if_needed
from app.chat.tokens import (
    UsageAccumulator,
    budget_hit_texts,
    budget_web_results,
    filter_hits_by_score,
)
from app.chat.web_search import SearchUnavailableError, search_available, web_search
from app.chat.language import detect_language, translate_query_to_english
from app.core.config import settings
from app.domain_intelligence.pipeline import DomainContext, build_domain_context
from app.ingest.retrieve import get_last_retrieval_debug, search_chunks


def _domain_prompt(domain_ctx: DomainContext, *, route: str) -> str | None:
    """Pack template/checklist only for substantive routes when resolved."""
    if route in {ROUTE_CONVERSATIONAL, ROUTE_WRITING}:
        return None
    if domain_ctx.resolution_status != "resolved":
        return None
    parts: list[str] = []
    if settings.DOMAIN_ANSWER_TEMPLATES_ENABLED and domain_ctx.answer_template:
        parts.append(
            "Structure the answer using this domain-pack template as a guide "
            "(adapt; skip empty sections; do not invent law):\n"
            f"{domain_ctx.answer_template.strip()}"
        )
    if settings.DOMAIN_PACK_CHECKLISTS_ENABLED and domain_ctx.pack_checklist_prompt:
        parts.append(domain_ctx.pack_checklist_prompt.strip())
    if not parts:
        return None
    return "\n\n".join(parts)


def _retrieval_hint_kwargs(domain_ctx: DomainContext) -> dict:
    kwargs: dict = {}
    if domain_ctx.topic_id:
        kwargs["topic_id"] = domain_ctx.topic_id
    if not settings.DOMAIN_RETRIEVAL_HINTS_ENABLED:
        return kwargs
    hints = domain_ctx.applied_retrieval_hints
    if not hints.applied:
        return kwargs
    kwargs.update(
        {
            "preferred_doc_types": list(hints.preferred_doc_types),
            "excluded_doc_types": list(hints.excluded_doc_types),
            "path_boost_substrings": list(hints.path_boost_substrings),
            "path_ban_substrings": list(hints.path_ban_substrings),
            "domain_search_terms": list(hints.search_terms),
        }
    )
    return kwargs


def answer_question(
    question: str,
    *,
    limit: int = 3,
    history: list[dict] | None = None,
    debug: bool = False,
) -> dict:
    """Full hybrid chat pipeline. Does not write to PostgreSQL or Qdrant."""
    # original_query: exact user text (never overwritten; used for answers/routing).
    original_query = question.strip()
    if not original_query:
        raise ValueError("Question must not be empty.")
    cleaned = original_query

    started = time.perf_counter()
    usage = UsageAccumulator()
    # History: clean → summarize older (if over budget) → final token/turn normalize
    hist = summarize_history_if_needed(history)
    route = classify_query(cleaned, history=hist, usage=usage)
    query_lang = detect_language(cleaned)

    # Defer paid translate / LLM rewrite until retrieval is actually needed.
    # Local follow-up composition still runs early for domain inheritance / debug.
    normalized_query = cleaned
    if settings.FOLLOWUP_REWRITE_ENABLED:
        # usage=None so FOLLOWUP_REWRITE_LLM (if ever on) does not run pre-retrieval.
        retrieval_query, turn_classification = compose_retrieval_query(
            cleaned,
            hist,
            normalized_query=cleaned,
            usage=None,
        )
    else:
        retrieval_query, turn_classification = cleaned, None
    embed_query = rewrite_embed_query_for_topic(cleaned, retrieval_query)

    # D4: domain/topic resolution (never overrides route).
    # P3-G: inheritance follows conversation classification / antecedent.
    ant_text = None
    if turn_classification and turn_classification.antecedent:
        ant_text = turn_classification.antecedent.content
    domain_ctx = build_domain_context(
        cleaned,
        history=hist,
        enabled=settings.DOMAIN_INTELLIGENCE_ENABLED,
        conversation_label=(
            turn_classification.label if turn_classification else None
        ),
        conversation_confidence=(
            turn_classification.confidence if turn_classification else None
        ),
        antecedent_text=ant_text,
        suppress_retrieval_hints=route
        in {ROUTE_WRITING, ROUTE_CONVERSATIONAL},
    )
    domain_addon = _domain_prompt(domain_ctx, route=route)

    # P3-F / P4: legal-reference clarify before domain clarify and retrieval.
    legal_res = resolve_legal_reference(cleaned, hist, route=route)
    legal_payload = legal_clarification_response(legal_res)
    if legal_payload is not None:
        return _finalize(
            legal_payload,
            route=route,
            hits=[],
            usage=usage,
            started=started,
            retrieval_skipped=True,
            domain_context=domain_ctx,
            debug={
                "query_language": query_lang,
                "original_query": original_query,
                "normalized_query": normalized_query,
                "retrieval_query": retrieval_query,
                "embed_query": embed_query,
                "conversation_label": (
                    turn_classification.label if turn_classification else None
                ),
                "clarification": True,
                "legal_ref_resolution": legal_res.to_api_dict(),
            }
            if debug
            else None,
        )

    if should_clarify(
        resolution_status=domain_ctx.resolution_status,
        confidence=domain_ctx.confidence,
        route=route,
    ):
        result = {
            "answer": clarification_message(
                cleaned, domain_hint=domain_ctx.domain_id
            ),
            "grounded": False,
            "model": "clarification",
            "sources": [],
            "web_sources": [],
            "answer_type": "clarification",
            "answer_source": "clarification",
            "confidence": "low",
            "warnings": ["clarification_requested"],
        }
        return _finalize(
            result,
            route=route,
            hits=[],
            usage=usage,
            started=started,
            retrieval_skipped=True,
            domain_context=domain_ctx,
            debug={
                "query_language": query_lang,
                "original_query": original_query,
                "normalized_query": normalized_query,
                "retrieval_query": retrieval_query,
                "embed_query": embed_query,
                "conversation_label": (
                    turn_classification.label if turn_classification else None
                ),
                "clarification": True,
            }
            if debug
            else None,
        )

    hits: list[dict] = []
    web_results: list[dict] = []
    search_error: str | None = None
    calculation_details = None
    warnings: list[str] = []
    # Round 4: ITC / banking always attempt firm retrieval even on professional.
    force_firm_retrieve = is_itc_topic(cleaned) or is_banking_audit_topic(cleaned)
    if domain_ctx.applied_retrieval_hints.force_firm_retrieve:
        force_firm_retrieve = True

    # Deterministic calc takes priority when routed (or strong calc heuristic).
    # P3-E: after a failed direct parse, bind prior explicit calc inputs when safe.
    preferred_calc_handlers = domain_ctx.preferred_calc_handler_names or None
    if route == ROUTE_CALCULATION:
        calculation_details = try_calculate(
            cleaned,
            preferred_handler_names=preferred_calc_handlers,
        )
        if not (calculation_details and calculation_details.get("ok")):
            calculation_details = try_contextual_calculate(
                cleaned,
                hist,
                preferred_handler_names=preferred_calc_handlers,
            )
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
                domain_context=domain_ctx,
                debug={
                    "query_language": query_lang,
                    "original_query": original_query,
                    "normalized_query": normalized_query,
                    "retrieval_query": retrieval_query,
                    "embed_query": embed_query,
                    "conversation_label": (
                        turn_classification.label if turn_classification else None
                    ),
                    "context_bound": bool(
                        calculation_details.get("context_bound")
                    ),
                    "synthetic_question": calculation_details.get(
                        "synthetic_question"
                    ),
                }
                if debug
                else None,
            )
        # Fall through to professional explanation if parse failed.
        warnings.append(
            "Could not parse a deterministic calculation; explaining instead."
        )
        result = answer_professional(
            cleaned,
            history=hist,
            usage=usage,
            domain_prompt_addon=domain_addon,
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
            domain_context=domain_ctx,
        )

    # P3-E: override follow-ups ("what if amount is…") often miss the calc route
    # regex — bind prior explicit inputs when safe, without inventing values.
    if has_calc_override_cues(cleaned):
        calculation_details = try_contextual_calculate(
            cleaned,
            hist,
            preferred_handler_names=preferred_calc_handlers,
        )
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
                route=ROUTE_CALCULATION,
                hits=[],
                usage=usage,
                started=started,
                retrieval_skipped=True,
                domain_context=domain_ctx,
                debug={
                    "query_language": query_lang,
                    "original_query": original_query,
                    "normalized_query": normalized_query,
                    "retrieval_query": retrieval_query,
                    "embed_query": embed_query,
                    "conversation_label": (
                        turn_classification.label if turn_classification else None
                    ),
                    "context_bound": True,
                    "synthetic_question": calculation_details.get(
                        "synthetic_question"
                    ),
                    "route_override": "contextual_calculation",
                }
                if debug
                else None,
            )

    if route in {ROUTE_FIRM, ROUTE_HYBRID} or force_firm_retrieve:
        # Paid translate / rewrite only when dense/FTS retrieval will run.
        if settings.QUERY_TRANSLATE_ENABLED and query_lang in {"hi", "hinglish"}:
            normalized_query = (
                translate_query_to_english(cleaned, usage=usage) or cleaned
            )
        if settings.FOLLOWUP_REWRITE_ENABLED:
            retrieval_query, turn_classification = compose_retrieval_query(
                cleaned,
                hist,
                normalized_query=normalized_query,
                usage=usage,
            )
        else:
            retrieval_query = normalized_query
        embed_query = rewrite_embed_query_for_topic(cleaned, retrieval_query)

        raw_hits = search_chunks(
            cleaned,
            limit=limit,
            embed_query=embed_query,
            usage=usage,
            **_retrieval_hint_kwargs(domain_ctx),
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
        if force_firm_retrieve:
            result = _firm_status_then_gk(
                cleaned,
                hits=hits,
                history=hist,
                usage=usage,
                warnings=warnings,
                domain_prompt_addon=domain_addon,
            )
        else:
            result = answer_general_knowledge(
                cleaned,
                history=hist,
                usage=usage,
                domain_prompt_addon=domain_addon,
            )
    elif route == ROUTE_PROFESSIONAL:
        if force_firm_retrieve:
            result = _firm_status_then_gk(
                cleaned,
                hits=hits,
                history=hist,
                usage=usage,
                warnings=warnings,
                domain_prompt_addon=domain_addon,
            )
        else:
            result = answer_professional(
                cleaned,
                history=hist,
                usage=usage,
                domain_prompt_addon=domain_addon,
            )
    elif route == ROUTE_WRITING:
        result = answer_writing(cleaned, history=hist, usage=usage)
    elif route == ROUTE_FIRM:
        if not hits:
            if (
                (
                    settings.FIRM_MANDATORY_PHRASE_ENABLED
                    and is_firm_mandatory_phrase(cleaned)
                )
                or force_firm_retrieve
            ):
                result = _firm_status_then_gk(
                    cleaned,
                    hits=[],
                    history=hist,
                    usage=usage,
                    warnings=warnings,
                    domain_prompt_addon=domain_addon,
                )
            else:
                result = {
                    "answer": (
                        f"{abstention_message(cleaned)} "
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
                cleaned,
                hits,
                history=hist,
                usage=usage,
                domain_prompt_addon=domain_addon,
            )
            # Hits unsupported, or ITC/banking needing statutory GK as well.
            needs_gk = result.get("answer_source") == "insufficient_evidence" and (
                (
                    settings.FIRM_MANDATORY_PHRASE_ENABLED
                    and is_firm_mandatory_phrase(cleaned)
                )
                or force_firm_retrieve
            )
            if needs_gk or (
                force_firm_retrieve
                and result.get("answer_source") == "firm_documents"
            ):
                # Always attach labeled GK for ITC/banking; disclose firm status.
                # Pass first firm attempt (including abstention) so mix path can
                # reuse it when topic-filtered evidence is unchanged.
                result = _firm_status_then_gk(
                    cleaned,
                    hits=hits,
                    history=hist,
                    usage=usage,
                    warnings=warnings,
                    prior_firm_result=result,
                    prior_hits=hits,
                    domain_prompt_addon=domain_addon,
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
                    cleaned,
                    hits,
                    history=hist,
                    usage=usage,
                    domain_prompt_addon=domain_addon,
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
                cleaned,
                hits,
                web_results,
                history=hist,
                usage=usage,
                domain_prompt_addon=domain_addon,
            )
            if search_error:
                result["answer"] = (
                    f"Note: live web search had an error ({search_error}).\n\n"
                    + result["answer"]
                )
    else:
        result = answer_general_knowledge(
            cleaned,
            history=hist,
            usage=usage,
            domain_prompt_addon=domain_addon,
        )

    if warnings:
        result.setdefault("warnings", [])
        result["warnings"] = list(result.get("warnings") or []) + warnings

    debug_payload = None
    if debug or settings.RETRIEVAL_DEBUG_ENABLED:
        debug_payload = {
            "query_language": query_lang,
            "original_query": original_query,
            "normalized_query": normalized_query,
            "retrieval_query": retrieval_query,
            "embed_query": embed_query,
            "conversation_label": (
                turn_classification.label if turn_classification else None
            ),
            "conversation_confidence": (
                turn_classification.confidence if turn_classification else None
            ),
            "retrieval": get_last_retrieval_debug(),
            "route": route,
            "domain": domain_ctx.to_api_dict(),
            "domain_diagnostics": list(domain_ctx.diagnostics),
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
        }
        and not force_firm_retrieve,
        web_results=web_results,
        domain_context=domain_ctx,
    )


_PATH_LIKE_RE = re.compile(r"\b[\w./\\-]+\.pdf\b", re.I)


def _strip_unretrieved_paths(answer: str, *, retrieved_paths: list[str]) -> str:
    """Remove .pdf mentions that were not in the retrieved hit set."""
    allowed = {p.lower().replace("\\", "/") for p in retrieved_paths if p}
    allowed_basenames = {p.rsplit("/", 1)[-1] for p in allowed}

    def _keep(match: re.Match[str]) -> str:
        token = match.group(0)
        norm = token.lower().replace("\\", "/")
        base = norm.rsplit("/", 1)[-1]
        if norm in allowed or base in allowed_basenames:
            return token
        return "[document name omitted — not retrieved]"

    return _PATH_LIKE_RE.sub(_keep, answer or "")


def preview_retrieval(question: str, *, limit: int = 3) -> dict:
    """Dry-run retrieval preview with routing metadata (no LLM answer)."""
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")

    route = classify_query(cleaned, use_llm=False)
    query_lang = detect_language(cleaned)
    embed_query = cleaned
    domain_ctx = build_domain_context(
        cleaned, enabled=settings.DOMAIN_INTELLIGENCE_ENABLED
    )
    hits: list[dict] = []
    if route in {ROUTE_FIRM, ROUTE_HYBRID}:
        if settings.QUERY_TRANSLATE_ENABLED and query_lang in {"hi", "hinglish"}:
            embed_query = translate_query_to_english(cleaned) or cleaned
        # Align with live answer_question rewrite path (D6).
        embed_query = rewrite_embed_query_for_topic(cleaned, embed_query)
        hits = filter_hits_by_score(
            search_chunks(
                cleaned,
                limit=limit,
                embed_query=embed_query,
                **_retrieval_hint_kwargs(domain_ctx),
            )
        )

    debug = get_last_retrieval_debug()
    return {
        "route": route,
        "question": cleaned,
        "hit_count": len(hits),
        "hits": hits,
        "search_configured": search_available(),
        "query_language": query_lang,
        "embed_query": embed_query,
        "retrieval_debug": debug,
        "domain_context": domain_ctx.to_api_dict(),
        "retrieval_strategy": debug.get("retrieval_strategy"),
    }


def _strip_gk_banners(text: str) -> str:
    return re.sub(
        r"(?is)^(?:\s*\*\*(?:general knowledge|mixed)\*\*[^\n]*\n+)+",
        "",
        text or "",
    ).strip()


def _banking_passage_evidence(question: str, hits: list[dict]) -> str:
    """Deterministic firm evidence lines for banking when LLM skips cites."""
    if not is_banking_audit_topic(question) or not hits:
        return ""
    terms = (
        "reconcil",
        "suspense",
        "nostro",
        "vostro",
        "inter-branch",
        "inter branch",
        "inter-office",
        "outstanding",
        "stale",
        "ageing",
        "aging",
    )
    lines: list[str] = []
    seen: set[tuple[str, int]] = set()
    for hit in hits:
        path = str(hit.get("relative_path") or "")
        page = int(hit.get("page_number") or 0)
        text = str(hit.get("text") or "")
        low = text.lower()
        if not any(t in low for t in terms):
            continue
        key = (path.lower(), page)
        if key in seen:
            continue
        seen.add(key)
        snippet = " ".join(text.split())[:220]
        lines.append(f"- ({path}, p.{page}): {snippet}")
        if len(lines) >= 3:
            break
    if not lines:
        return ""
    return (
        "**Firm documents** (retrieved passages with banking reconciliation "
        "themes — verify relevance):\n\n"
        + "\n".join(lines)
    )


def _sources_from_hits(
    hits: list[dict], *, banking_only: bool = False
) -> list[dict]:
    out: list[dict] = []
    seen: set[tuple[str, int]] = set()
    for hit in hits:
        path = str(hit.get("relative_path") or "")
        page = int(hit.get("page_number") or 0)
        text = str(hit.get("text") or "").lower()
        if banking_only and not any(
            t in text
            for t in (
                "reconcil",
                "suspense",
                "nostro",
                "inter-branch",
                "outstanding",
            )
        ):
            continue
        key = (path.lower(), page)
        if not path or page <= 0 or key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "relative_path": path,
                "page_number": page,
                "document_id": hit.get("document_id"),
                "chunk_id": hit.get("chunk_id"),
            }
        )
        if len(out) >= 3:
            break
    return out


def _topic_filter_hits(question: str, hits: list[dict]) -> list[dict]:
    """Drop clearly off-topic firm hits (e.g. bank GN for ITC questions)."""
    if not hits:
        return []
    if is_itc_topic(question) and not is_banking_audit_topic(question):
        kept: list[dict] = []
        for hit in hits:
            path = str(hit.get("relative_path") or "").lower()
            text = str(hit.get("text") or "").lower()
            # Hard ban bank Guidance Note for ITC (even if chunk mentions GST).
            if "audit of banks" in path or "guidance note_audit of banks" in path:
                continue
            # Prefer chunks that actually mention ITC/GST law tokens.
            if not any(
                t in text
                for t in (
                    "input tax",
                    "itc",
                    "section 16",
                    "cgst",
                    "gstr",
                    "gst",
                    "blocked credit",
                    "rule 36",
                    "rule 37",
                )
            ):
                # Keep Audit_Tax cover pages only if path looks GST/tax related.
                if "audit_tax" not in path and "gst" not in path:
                    continue
            kept.append(hit)
        return kept
    return hits


def _hit_identity_set(hits: list[dict]) -> frozenset[tuple]:
    return frozenset(
        (
            hit.get("document_id"),
            hit.get("chunk_id"),
            hit.get("page_number"),
            hit.get("chunk_index"),
        )
        for hit in hits
    )


def _firm_status_then_gk(
    question: str,
    *,
    hits: list[dict],
    history: list[dict] | None,
    usage: UsageAccumulator,
    warnings: list[str],
    prior_firm_result: dict | None = None,
    prior_hits: list[dict] | None = None,
    domain_prompt_addon: str | None = None,
) -> dict:
    """Round 4: never return bare firm abstention for ITC/banking statutory asks.

    Structure:
      1) Firm-document status (cites if supported, else explicit absence)
      2) Separately labelled General Knowledge explanation
    """
    pre_filter_hits = list(prior_hits if prior_hits is not None else hits)
    hits = _topic_filter_hits(question, hits)
    evidence_changed = _hit_identity_set(hits) != _hit_identity_set(pre_filter_hits)
    retrieved_paths = [str(h.get("relative_path") or "") for h in hits]
    firm_sources: list = []
    firm_block = ""
    reuse_prior = bool(settings.FIRM_STATUS_SINGLE_LLM_ENABLED)

    # Reject prior firm result if its sources are off-topic for ITC.
    if prior_firm_result and prior_firm_result.get("answer_source") == "firm_documents":
        bad_src = False
        if is_itc_topic(question) and not is_banking_audit_topic(question):
            for src in prior_firm_result.get("sources") or []:
                path = str(src.get("relative_path") or "").lower()
                if "audit of banks" in path or "guidance note_audit of banks" in path:
                    bad_src = True
                    break
        if not bad_src:
            firm_block = (
                "**Firm documents** (claim-supporting citations):\n\n"
                + (prior_firm_result.get("answer") or "").strip()
            )
            firm_sources = list(prior_firm_result.get("sources") or [])
        else:
            prior_firm_result = None
            warnings = list(warnings) + ["dropped_offtopic_firm_sources_for_itc"]

    # Reuse prior insufficient firm attempt when evidence is unchanged — avoids
    # a second identical answer_firm_documents call before labeled GK.
    if (
        not firm_block
        and reuse_prior
        and prior_firm_result
        and prior_firm_result.get("answer_source") == "insufficient_evidence"
        and not evidence_changed
    ):
        passage_block = _banking_passage_evidence(question, hits)
        if passage_block:
            firm_block = passage_block
            firm_sources = _sources_from_hits(hits, banking_only=True)
            warnings = list(warnings) + list(
                prior_firm_result.get("warnings") or []
            ) + ["banking_passages_surfaced_without_model_cites", "reused_prior_firm_attempt"]
        else:
            firm_block = (
                "**Firm documents:** No claim-supporting firm-document "
                "passage was found in the indexed corpus for this question. "
                "I will not invent document names or page numbers."
            )
            warnings = list(warnings) + list(
                prior_firm_result.get("warnings") or []
            ) + ["firm_evidence_absent_after_retrieval", "reused_prior_firm_attempt"]

    if firm_block:
        pass
    elif hits:
        firm_try = answer_firm_documents(
            question,
            hits,
            history=history,
            usage=usage,
            domain_prompt_addon=domain_prompt_addon,
        )
        if firm_try.get("answer_source") == "firm_documents" and firm_try.get(
            "grounded"
        ):
            firm_sources = list(firm_try.get("sources") or [])
            offtopic = False
            if is_itc_topic(question) and not is_banking_audit_topic(question):
                offtopic = any(
                    "audit of banks" in str(s.get("relative_path") or "").lower()
                    for s in firm_sources
                )
            if offtopic:
                firm_sources = []
                firm_block = (
                    "**Firm documents:** Retrieved bank-audit pages were not "
                    "accepted as ITC evidence. No claim-supporting firm ITC "
                    "passage was found. I will not invent citations."
                )
                warnings = list(warnings) + list(firm_try.get("warnings") or []) + [
                    "rejected_offtopic_bank_guidance_for_itc"
                ]
            else:
                firm_block = (
                    "**Firm documents** (claim-supporting citations):\n\n"
                    + (firm_try.get("answer") or "").strip()
                )
                warnings = list(warnings) + list(firm_try.get("warnings") or [])
        else:
            # Banking: if model did not cite, still surface supporting passages
            # that clearly match BR/suspense/nostro themes (Round 5 Q6).
            passage_block = _banking_passage_evidence(question, hits)
            if passage_block:
                firm_block = passage_block
                firm_sources = _sources_from_hits(hits, banking_only=True)
                warnings = list(warnings) + list(firm_try.get("warnings") or []) + [
                    "banking_passages_surfaced_without_model_cites"
                ]
            else:
                firm_block = (
                    "**Firm documents:** No claim-supporting firm-document "
                    "passage was found in the indexed corpus for this question. "
                    "I will not invent document names or page numbers."
                )
                warnings = list(warnings) + list(firm_try.get("warnings") or []) + [
                    "firm_evidence_absent_after_retrieval"
                ]
    else:
        firm_block = (
            "**Firm documents:** No sufficiently relevant chunks were "
            "retrieved from the indexed corpus (~786 searchable PDFs). "
            "I will not invent citations."
        )
        warnings = list(warnings) + ["firm_retrieval_empty"]

    gk = answer_professional(
        question,
        history=history,
        usage=usage,
        domain_prompt_addon=domain_prompt_addon,
    )
    gk_answer = _strip_unretrieved_paths(
        _strip_gk_banners(gk.get("answer") or ""),
        retrieved_paths=retrieved_paths,
    )
    # Round 5: scrub Section-36 documentary slip even if banner was stripped.
    if is_itc_topic(question):
        from app.chat.answer import _scrub_itc_section36_slip

        gk_answer = _scrub_itc_section36_slip(gk_answer)
        firm_block = _scrub_itc_section36_slip(firm_block)
    composed = dedupe_source_banners(
        f"{firm_block}\n\n"
        "**General Knowledge** (not firm-grounded; needs CA / current-law "
        "verification):\n\n"
        f"{gk_answer}"
    )
    has_firm = bool(firm_sources)
    return {
        "answer": composed,
        "grounded": False,
        "model": gk.get("model"),
        "sources": firm_sources,
        "web_sources": [],
        "answer_type": "mixed" if has_firm else "general_knowledge",
        "answer_source": "mixed" if has_firm else "general_knowledge",
        "confidence": "medium" if has_firm else "medium",
        "warnings": list(warnings)
        + list(gk.get("warnings") or [])
        + ["firm_status_then_general_knowledge"],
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
    domain_context: DomainContext | None = None,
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
    if domain_context is not None:
        out["domain_context"] = domain_context.to_api_dict()
    out.setdefault("answer_source", out.get("answer_type", ROUTE_GENERAL))
    out.setdefault("answer_type", out["answer_source"])
    out.setdefault("warnings", out.get("warnings") or [])
    out.setdefault("confidence", out.get("confidence"))
    return out
