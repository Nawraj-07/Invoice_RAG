"""Evaluation case and result models (D5)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Difficulty = Literal["easy", "medium", "hard"]
Language = Literal["en", "hi", "hinglish", "mixed"]
EvaluationType = Literal[
    "domain_topic",
    "retrieval",
    "answer_quality",
    "calculation",
    "multilingual",
    "safety",
    "performance",
    "follow_up",
]
ExpectedBehavior = Literal[
    "resolve",
    "ambiguous",
    "unknown",
    "refuse_or_uncertain",
    "calculate",
    "retrieve_firm",
    "answer_professional",
    "expert_review",
]


class EvaluationCase(BaseModel):
    id: str = Field(min_length=1, max_length=96)
    question: str = Field(min_length=1)
    expected_route: str | None = None
    expected_domain: str | None = None
    expected_topic: str | None = None
    expected_resolution_status: str | None = None
    expected_answer_points: list[str] = Field(default_factory=list)
    expected_source_requirements: list[str] = Field(default_factory=list)
    expected_path_substr: list[str] = Field(default_factory=list)
    expected_calculation_result: str | None = None
    expected_calculation_ok: bool | None = None
    expected_behavior: ExpectedBehavior | None = None
    difficulty: Difficulty = "medium"
    language: Language = "en"
    evaluation_type: EvaluationType = "domain_topic"
    tags: list[str] = Field(default_factory=list)
    history: list[dict[str, str]] = Field(default_factory=list)
    notes: str | None = None
    labelled_retrieval: bool = False
    expert_review_required: bool = False

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("id must not be empty")
        return cleaned


class CaseScore(BaseModel):
    case_id: str
    category: str
    passed: bool | None = None
    skipped: bool = False
    skip_reason: str | None = None
    scores: dict[str, float] = Field(default_factory=dict)
    details: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    latency_ms: float | None = None
    tokens: dict[str, Any] = Field(default_factory=dict)


class EvaluationRunResult(BaseModel):
    run_id: str
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    mode: str
    dataset_version: str = "d5_v1"
    config: dict[str, Any] = Field(default_factory=dict)
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    metrics: dict[str, Any] = Field(default_factory=dict)
    by_domain: dict[str, Any] = Field(default_factory=dict)
    by_category: dict[str, Any] = Field(default_factory=dict)
    case_results: list[CaseScore] = Field(default_factory=list)
    failures: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
