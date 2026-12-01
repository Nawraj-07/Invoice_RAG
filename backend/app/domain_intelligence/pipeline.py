"""D4 helpers: resolve domain/topic and build safe chat-pipeline context.

Does not replace route classification. Failures degrade to empty context.
"""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

from app.domain_intelligence.calc_handlers import (
    CALC_HANDLER_ALLOWLIST,
    resolve_allowed_handler_names,
)
from app.domain_intelligence.registry import DomainRegistry, get_registry
from app.domain_intelligence.resolution import DomainResolution
from app.domain_intelligence.resolver import resolve_domain_topic
from app.domain_intelligence.schemas import Checklist, DomainTopic, RetrievalHints
from app.ingest.doc_type import DOC_TYPES

logger = logging.getLogger("ca_agent.domain_pipeline")

_SUPPORTED_META_FILTER_KEYS = frozenset()  # none live in Qdrant query today


class AppliedRetrievalHints(BaseModel):
    search_terms: list[str] = Field(default_factory=list)
    preferred_doc_types: list[str] = Field(default_factory=list)
    excluded_doc_types: list[str] = Field(default_factory=list)
    path_boost_substrings: list[str] = Field(default_factory=list)
    path_ban_substrings: list[str] = Field(default_factory=list)
    force_firm_retrieve: bool = False
    ignored_metadata_filters: list[str] = Field(default_factory=list)
    applied: bool = False


class DomainContext(BaseModel):
    """Sanitized domain intelligence for orchestration + API metadata."""

    domain_id: str | None = None
    domain_name: str | None = None
    topic_id: str | None = None
    topic_name: str | None = None
    confidence: float = 0.0
    resolution_status: str = "unknown"
    resolution_reason: str = ""
    matched_aliases: list[str] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    matched_references: list[str] = Field(default_factory=list)
    applied_retrieval_hints: AppliedRetrievalHints = Field(
        default_factory=AppliedRetrievalHints
    )
    checklist_ids: list[str] = Field(default_factory=list)
    calculation_handler_id: str | None = None
    # Internal (not always projected to API)
    answer_template: str | None = None
    pack_checklist_prompt: str | None = None
    preferred_calc_handler_names: list[str] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
    fallback: bool = False

    def to_api_dict(self) -> dict[str, Any]:
        """Public response slice — no prompts or pack dumps."""
        return {
            "domain_id": self.domain_id,
            "domain_name": self.domain_name,
            "topic_id": self.topic_id,
            "topic_name": self.topic_name,
            "confidence": self.confidence,
            "resolution_status": self.resolution_status,
            "resolution_reason": self.resolution_reason,
            "matched_aliases": list(self.matched_aliases)[:8],
            "matched_keywords": list(self.matched_keywords)[:12],
            "matched_references": list(self.matched_references)[:8],
            "applied_retrieval_hints": self.applied_retrieval_hints.model_dump(),
            "checklist_ids": list(self.checklist_ids),
            "calculation_handler_id": self.calculation_handler_id,
        }

    def prompt_addon(self) -> str:
        """Template + pack checklist guidance for answer generation."""
        parts: list[str] = []
        if self.answer_template:
            parts.append(
                "Structure the answer using this domain-pack template as a guide "
                "(adapt; skip empty sections; do not invent law):\n"
                f"{self.answer_template.strip()}"
            )
        if self.pack_checklist_prompt:
            parts.append(self.pack_checklist_prompt.strip())
        if not parts:
            return ""
        return "\n\n" + "\n\n".join(parts)


def _empty_context(
    *,
    resolution: DomainResolution | None = None,
    diagnostics: list[str] | None = None,
    fallback: bool = False,
) -> DomainContext:
    ctx = DomainContext(
        diagnostics=list(diagnostics or []),
        fallback=fallback,
    )
    if resolution is not None:
        ctx.domain_id = resolution.domain_id
        ctx.domain_name = resolution.domain_name
        ctx.topic_id = resolution.topic_id
        ctx.topic_name = resolution.topic_name
        ctx.confidence = resolution.confidence
        ctx.resolution_status = resolution.resolution_status
        ctx.resolution_reason = resolution.resolution_reason
        ctx.matched_aliases = list(resolution.matched_aliases)
        ctx.matched_keywords = list(resolution.matched_keywords)
        ctx.matched_references = list(resolution.matched_references)
    return ctx


def _sanitize_doc_types(values: list[str], *, diagnostics: list[str]) -> list[str]:
    allowed = set(DOC_TYPES)
    out: list[str] = []
    for v in values or []:
        if v in allowed:
            out.append(v)
        else:
            diagnostics.append(f"ignored_invalid_doc_type:{v}")
    return out


def _format_checklist(checklist: Checklist) -> str:
    lines = [
        f"Suggested professional checklist ({checklist.name}) — "
        "guidance only, not exhaustive statutory requirements unless the "
        "source text establishes that:"
    ]
    if checklist.applicability_notes:
        lines.append(f"Applicability note: {checklist.applicability_notes}")
    for item in checklist.items[:12]:
        bullet = f"- {item.text.strip()}"
        lines.append(bullet)
    return "\n".join(lines)


def _build_applied_hints(
    hints: RetrievalHints,
    *,
    apply: bool,
    diagnostics: list[str],
) -> AppliedRetrievalHints:
    ignored_meta = sorted(hints.metadata_filters.keys())
    for key in ignored_meta:
        diagnostics.append(f"unsupported_metadata_filter:{key}")
        logger.info(
            "domain_retrieval ignored unsupported metadata_filter key=%s",
            key,
        )

    if not apply:
        return AppliedRetrievalHints(
            ignored_metadata_filters=ignored_meta,
            applied=False,
        )

    preferred = _sanitize_doc_types(hints.preferred_doc_types, diagnostics=diagnostics)
    excluded = _sanitize_doc_types(hints.excluded_doc_types, diagnostics=diagnostics)
    # Soft: never exclude everything useful — drop excluded that overlap preferred
    excluded = [d for d in excluded if d not in preferred]

    return AppliedRetrievalHints(
        search_terms=list(hints.search_terms)[:4],
        preferred_doc_types=preferred,
        excluded_doc_types=excluded,
        path_boost_substrings=list(hints.path_boost_substrings)[:8],
        path_ban_substrings=list(hints.path_ban_substrings)[:8],
        force_firm_retrieve=bool(hints.force_firm_retrieve),
        ignored_metadata_filters=ignored_meta,
        applied=True,
    )


def build_domain_context(
    question: str,
    *,
    history: list[dict] | None = None,
    registry: DomainRegistry | None = None,
    enabled: bool = True,
    conversation_label: str | None = None,
    conversation_confidence: str | None = None,
    antecedent_text: str | None = None,
    suppress_retrieval_hints: bool = False,
) -> DomainContext:
    """Resolve domain/topic and attach pack guidance when status is ``resolved``.

    ``conversation_*`` align inheritance with P3-C labels (P3-G).
    ``suppress_retrieval_hints`` clears soft filters for writing/conversational
    routes so specialist packs cannot force firm retrieval onto general asks.
    """
    if not enabled:
        return _empty_context(diagnostics=["domain_intelligence_disabled"])

    try:
        resolution = resolve_domain_topic(
            question,
            history=history,
            registry=registry,
            conversation_label=conversation_label,
            conversation_confidence=conversation_confidence,
            antecedent_text=antecedent_text,
        )
    except Exception as exc:  # noqa: BLE001 — never break chat
        logger.warning("domain resolver failed: %s", exc)
        return _empty_context(
            diagnostics=[f"resolver_failure:{type(exc).__name__}"],
            fallback=True,
        )

    diagnostics: list[str] = []
    status = resolution.resolution_status
    logger.info(
        "domain_resolved status=%s domain=%s topic=%s conf=%.3f",
        status,
        resolution.domain_id,
        resolution.topic_id,
        resolution.confidence,
    )

    # Only fully resolved topics drive retrieval/template/checklist/calc hints.
    if status != "resolved" or not resolution.domain_id or not resolution.topic_id:
        ctx = _empty_context(resolution=resolution, diagnostics=diagnostics)
        if status in {"ambiguous", "unknown", "disabled", "domain_only"}:
            diagnostics.append(f"soft_status:{status}")
            ctx.diagnostics = diagnostics
        return ctx

    try:
        reg = registry or get_registry()
        topic: DomainTopic = reg.get_topic(
            resolution.domain_id, resolution.topic_id
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "pack topic load failed domain=%s topic=%s err=%s",
            resolution.domain_id,
            resolution.topic_id,
            exc,
        )
        ctx = _empty_context(
            resolution=resolution,
            diagnostics=[f"pack_load_failure:{type(exc).__name__}"],
            fallback=True,
        )
        return ctx

    apply_hints = not suppress_retrieval_hints
    applied = _build_applied_hints(
        topic.retrieval_hints, apply=apply_hints, diagnostics=diagnostics
    )
    if suppress_retrieval_hints:
        diagnostics.append("retrieval_hints_suppressed_for_route")
        applied = AppliedRetrievalHints(applied=False)

    checklist_ids: list[str] = []
    checklist_parts: list[str] = []
    for cid in topic.checklist_ids:
        try:
            checklist = reg.get_checklist(resolution.domain_id, cid)
            checklist_ids.append(cid)
            checklist_parts.append(_format_checklist(checklist))
        except Exception as exc:  # noqa: BLE001
            diagnostics.append(f"missing_checklist:{cid}")
            logger.info("checklist missing id=%s err=%s", cid, type(exc).__name__)

    preferred_names = resolve_allowed_handler_names(topic.calculation_handlers)
    calc_id: str | None = None
    for hid in topic.calculation_handlers:
        if hid in CALC_HANDLER_ALLOWLIST:
            calc_id = hid
            break
        diagnostics.append(f"unsupported_calculation_handler:{hid}")

    if applied.applied:
        logger.info(
            "retrieval_hints_applied domain=%s topic=%s preferred=%s excluded=%s",
            resolution.domain_id,
            resolution.topic_id,
            applied.preferred_doc_types,
            applied.excluded_doc_types,
        )
    if checklist_ids:
        logger.info(
            "checklist_selected domain=%s ids=%s",
            resolution.domain_id,
            checklist_ids,
        )
    if calc_id:
        logger.info("calculation_handler_selected id=%s", calc_id)

    return DomainContext(
        domain_id=resolution.domain_id,
        domain_name=resolution.domain_name,
        topic_id=resolution.topic_id,
        topic_name=resolution.topic_name,
        confidence=resolution.confidence,
        resolution_status=status,
        resolution_reason=resolution.resolution_reason,
        matched_aliases=list(resolution.matched_aliases),
        matched_keywords=list(resolution.matched_keywords),
        matched_references=list(resolution.matched_references),
        applied_retrieval_hints=applied,
        checklist_ids=checklist_ids,
        calculation_handler_id=calc_id,
        answer_template=(topic.answer_template or None),
        pack_checklist_prompt=("\n\n".join(checklist_parts) or None),
        preferred_calc_handler_names=preferred_names,
        diagnostics=diagnostics,
        fallback=False,
    )
