"""Resolver output models (D3). Confidence is heuristic, not calibrated probability."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ResolutionStatus = Literal[
    "resolved",
    "domain_only",
    "ambiguous",
    "unknown",
    "disabled",
]


class CandidateMatch(BaseModel):
    domain_id: str
    domain_name: str
    topic_id: str | None = None
    topic_name: str | None = None
    score: float = 0.0
    matched_aliases: list[str] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    matched_references: list[str] = Field(default_factory=list)


class DomainResolution(BaseModel):
    """Explainable domain/topic resolution. Independent of chat routes."""

    domain_id: str | None = None
    domain_name: str | None = None
    topic_id: str | None = None
    topic_name: str | None = None
    confidence: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Heuristic 0–1 score; not a calibrated probability.",
    )
    matched_aliases: list[str] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    matched_references: list[str] = Field(default_factory=list)
    alternative_domains: list[CandidateMatch] = Field(default_factory=list)
    alternative_topics: list[CandidateMatch] = Field(default_factory=list)
    resolution_status: ResolutionStatus = "unknown"
    resolution_reason: str = ""
    query_language: str | None = None
