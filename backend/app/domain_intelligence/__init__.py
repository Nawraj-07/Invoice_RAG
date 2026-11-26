"""CA_AGENT Domain Pack foundation (D2) + resolver (D3) + pipeline helpers (D4).

Heavy chat-pipeline helpers are lazy-exported to avoid circular imports.
"""

from __future__ import annotations

from typing import Any

from app.domain_intelligence.loader import DomainPackError, load_pack, list_pack_ids
from app.domain_intelligence.registry import DomainRegistry, get_registry
from app.domain_intelligence.resolution import CandidateMatch, DomainResolution
from app.domain_intelligence.resolver import DomainTopicResolver, resolve_domain_topic
from app.domain_intelligence.schemas import (
    Checklist,
    DomainPack,
    DomainTopic,
    EvaluationCase,
    LegalReference,
    PackMetadata,
    RetrievalHints,
)

__all__ = [
    "CandidateMatch",
    "Checklist",
    "DomainContext",
    "DomainPack",
    "DomainPackError",
    "DomainResolution",
    "DomainRegistry",
    "DomainTopic",
    "DomainTopicResolver",
    "EvaluationCase",
    "LegalReference",
    "PackMetadata",
    "RetrievalHints",
    "build_domain_context",
    "get_registry",
    "list_pack_ids",
    "load_pack",
    "resolve_domain_topic",
]


def __getattr__(name: str) -> Any:
    if name in {"DomainContext", "build_domain_context"}:
        from app.domain_intelligence import pipeline as _pipeline

        return getattr(_pipeline, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
