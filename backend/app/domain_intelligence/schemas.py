"""Pydantic schemas for CA_AGENT Domain Packs (D2).

Configuration only — not legal advice. Legal references require verification.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.ingest.doc_type import DOC_TYPES

_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

VerificationStatus = Literal[
    "unverified",
    "verified",
    "needs_review",
    "superseded",
    "not_applicable",
]

ReferenceType = Literal[
    "Act",
    "Section",
    "Rule",
    "Standard",
    "Notification",
    "Circular",
    "Guidance",
    "Form",
    "Other",
]


def _require_id(value: str, *, field_name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty")
    if not _ID_RE.match(cleaned):
        raise ValueError(
            f"{field_name}={cleaned!r} must match {_ID_RE.pattern} "
            "(lowercase snake_case id)"
        )
    return cleaned


class PackMetadata(BaseModel):
    author: str | None = None
    owner: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    jurisdiction: str = "IN"
    language_support: list[str] = Field(default_factory=lambda: ["en", "hi", "hinglish"])
    tags: list[str] = Field(default_factory=list)


class LegalReference(BaseModel):
    """A cited provision. Presence ≠ current applicability."""

    reference_type: ReferenceType
    identifier: str = Field(min_length=1, max_length=128)
    title: str | None = None
    jurisdiction: str = "IN"
    effective_from: date | None = None
    effective_to: date | None = None
    source_url: str | None = None
    verification_status: VerificationStatus = "unverified"
    notes: str | None = Field(
        default=None,
        description="CA must verify current text; config is not advice.",
    )

    @model_validator(mode="after")
    def _date_range(self) -> LegalReference:
        if (
            self.effective_from is not None
            and self.effective_to is not None
            and self.effective_to < self.effective_from
        ):
            raise ValueError(
                f"legal reference {self.identifier!r}: effective_to "
                f"({self.effective_to}) is before effective_from "
                f"({self.effective_from})"
            )
        return self


class RetrievalHints(BaseModel):
    """Hints for future retrieval wiring (D4). Only existing doc_types are valid.

    metadata_filters keys are reserved for future use; they are NOT applied
    by Qdrant today (document_id is the only live filter key).
    """

    search_terms: list[str] = Field(default_factory=list)
    preferred_doc_types: list[str] = Field(default_factory=list)
    excluded_doc_types: list[str] = Field(default_factory=list)
    # Documented as unsupported at query time — stored for forward compatibility.
    metadata_filters: dict[str, str | int | bool] = Field(default_factory=dict)
    path_boost_substrings: list[str] = Field(default_factory=list)
    path_ban_substrings: list[str] = Field(default_factory=list)
    force_firm_retrieve: bool = False
    guidance: str | None = None

    @field_validator("preferred_doc_types", "excluded_doc_types")
    @classmethod
    def _valid_doc_types(cls, values: list[str]) -> list[str]:
        allowed = set(DOC_TYPES)
        bad = [v for v in values if v not in allowed]
        if bad:
            raise ValueError(
                f"invalid doc_type(s) {bad}; allowed={sorted(allowed)}"
            )
        return values


class ChecklistItem(BaseModel):
    id: str
    text: str = Field(min_length=1)
    actionable: bool = True

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        return _require_id(value, field_name="checklist item id")


class Checklist(BaseModel):
    id: str
    name: str = Field(min_length=1)
    description: str = ""
    items: list[ChecklistItem] = Field(default_factory=list)
    applicability_notes: str | None = None
    source_references: list[LegalReference] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        return _require_id(value, field_name="checklist id")

    @model_validator(mode="after")
    def _unique_item_ids(self) -> Checklist:
        seen: set[str] = set()
        for item in self.items:
            if item.id in seen:
                raise ValueError(
                    f"duplicate checklist item id {item.id!r} in checklist {self.id}"
                )
            seen.add(item.id)
        return self


class EvaluationCase(BaseModel):
    """Configuration / classification readiness case — not a legal correctness proof."""

    id: str
    question: str = Field(min_length=1)
    expected_domain: str
    expected_topic: str
    expected_route: str | None = None
    expected_concepts: list[str] = Field(default_factory=list)
    expected_source_types: list[str] = Field(default_factory=list)
    evaluation_notes: str | None = None

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        return _require_id(value, field_name="evaluation id")

    @field_validator("expected_domain", "expected_topic")
    @classmethod
    def _ref_ids(cls, value: str) -> str:
        return _require_id(value, field_name="expected domain/topic id")


class DomainTopic(BaseModel):
    id: str
    name: str = Field(min_length=1)
    description: str = ""
    aliases: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    related_topics: list[str] = Field(default_factory=list)
    legal_references: list[LegalReference] = Field(default_factory=list)
    retrieval_hints: RetrievalHints = Field(default_factory=RetrievalHints)
    answer_template: str | None = None
    checklist_ids: list[str] = Field(default_factory=list)
    evaluation_ids: list[str] = Field(default_factory=list)
    calculation_handlers: list[str] = Field(default_factory=list)
    enabled: bool = True

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        return _require_id(value, field_name="topic id")

    @field_validator("related_topics", "checklist_ids", "evaluation_ids")
    @classmethod
    def _id_lists(cls, values: list[str]) -> list[str]:
        return [_require_id(v, field_name="referenced id") for v in values]


class DomainPack(BaseModel):
    id: str
    name: str = Field(min_length=1)
    description: str = ""
    version: str = Field(min_length=1)
    enabled: bool = True
    topics: list[DomainTopic] = Field(default_factory=list)
    checklists: list[Checklist] = Field(default_factory=list)
    evaluations: list[EvaluationCase] = Field(default_factory=list)
    metadata: PackMetadata = Field(default_factory=PackMetadata)

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        return _require_id(value, field_name="domain id")

    @model_validator(mode="after")
    def _cross_validate(self) -> DomainPack:
        topic_ids = [t.id for t in self.topics]
        if len(topic_ids) != len(set(topic_ids)):
            raise ValueError(f"duplicate topic ids in domain {self.id}")

        checklist_ids = [c.id for c in self.checklists]
        if len(checklist_ids) != len(set(checklist_ids)):
            raise ValueError(f"duplicate checklist ids in domain {self.id}")

        evaluation_ids = [e.id for e in self.evaluations]
        if len(evaluation_ids) != len(set(evaluation_ids)):
            raise ValueError(f"duplicate evaluation ids in domain {self.id}")

        checklist_set = set(checklist_ids)
        evaluation_set = set(evaluation_ids)
        topic_set = set(topic_ids)

        for topic in self.topics:
            for cid in topic.checklist_ids:
                if cid not in checklist_set:
                    raise ValueError(
                        f"topic {topic.id} references missing checklist_id={cid!r}"
                    )
            for eid in topic.evaluation_ids:
                if eid not in evaluation_set:
                    raise ValueError(
                        f"topic {topic.id} references missing evaluation_id={eid!r}"
                    )
            for rid in topic.related_topics:
                if rid not in topic_set:
                    raise ValueError(
                        f"topic {topic.id} related_topics references unknown "
                        f"topic_id={rid!r}"
                    )

        for case in self.evaluations:
            if case.expected_domain != self.id:
                raise ValueError(
                    f"evaluation {case.id} expected_domain={case.expected_domain!r} "
                    f"does not match pack id={self.id!r}"
                )
            if case.expected_topic not in topic_set:
                raise ValueError(
                    f"evaluation {case.id} expected_topic={case.expected_topic!r} "
                    f"not found in domain {self.id}"
                )

        return self
