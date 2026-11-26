"""D4 — domain intelligence chat-pipeline integration tests."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from app.chat.calc import try_calculate
from app.chat.router import classify_query
from app.domain_intelligence.calc_handlers import (
    CALC_HANDLER_ALLOWLIST,
    resolve_allowed_handler_names,
)
from app.domain_intelligence.pipeline import (
    DomainContext,
    build_domain_context,
)
from app.domain_intelligence.registry import DomainRegistry
from app.domain_intelligence.resolution import DomainResolution
from app.ingest.retrieve import _apply_domain_pack_filters


@pytest.fixture()
def registry() -> DomainRegistry:
    reg = DomainRegistry()
    reg.reload()
    return reg


def test_build_context_gst_itc(registry: DomainRegistry):
    ctx = build_domain_context(
        "Explain ITC eligibility under section 16",
        registry=registry,
    )
    assert ctx.resolution_status == "resolved"
    assert ctx.domain_id == "gst"
    assert ctx.topic_id == "itc"
    assert ctx.applied_retrieval_hints.applied is True
    assert "itc_eligibility_review" in ctx.checklist_ids or ctx.checklist_ids
    assert ctx.answer_template
    api = ctx.to_api_dict()
    assert "answer_template" not in api
    assert "pack_checklist_prompt" not in api
    assert api["domain_id"] == "gst"


def test_build_context_domains_matrix(registry: DomainRegistry):
    cases = [
        ("What is the applicability of tax audit under Section 44AB?", "income_tax", "tax_audit"),
        ("Explain audit evidence requirements", "audit", "audit_evidence"),
        ("When should the first statutory auditor be appointed?", "company_law", "first_auditor"),
        ("Explain depreciation straight-line method concept", "accounting", "depreciation"),
        ("Mandatory fields on a GST tax invoice under Rule 46", "gst", "tax_invoice"),
        ("Define working capital", "accounting", "working_capital"),
    ]
    for q, domain, topic in cases:
        ctx = build_domain_context(q, registry=registry)
        assert ctx.domain_id == domain, (q, ctx)
        assert ctx.topic_id == topic, (q, ctx)
        assert ctx.resolution_status == "resolved"


def test_unknown_greeting_no_hints(registry: DomainRegistry):
    ctx = build_domain_context("hello", registry=registry)
    assert ctx.resolution_status == "unknown"
    assert ctx.applied_retrieval_hints.applied is False
    assert not ctx.checklist_ids
    assert not ctx.answer_template


def test_resolver_failure_fallback(registry: DomainRegistry):
    with patch(
        "app.domain_intelligence.pipeline.resolve_domain_topic",
        side_effect=RuntimeError("boom"),
    ):
        ctx = build_domain_context("Explain ITC", registry=registry)
    assert ctx.fallback is True
    assert any("resolver_failure" in d for d in ctx.diagnostics)


def test_disabled_intelligence_flag(registry: DomainRegistry):
    ctx = build_domain_context(
        "Explain ITC eligibility",
        registry=registry,
        enabled=False,
    )
    assert ctx.diagnostics == ["domain_intelligence_disabled"]
    assert ctx.resolution_status == "unknown"


def test_calc_allowlist_mapping():
    assert CALC_HANDLER_ALLOWLIST["gst_percent"] == "_gst"
    assert CALC_HANDLER_ALLOWLIST["tds_flat"] == "_tds_flat"
    names = resolve_allowed_handler_names(["gst_percent", "not_a_real_handler"])
    assert names == ["_gst"]


def test_try_calculate_prefers_allowlisted_without_breaking():
    # Existing GST calc still works; preferred order is a soft hint only.
    details = try_calculate(
        "Calculate GST at 18% on 10000",
        preferred_handler_names=["_gst"],
    )
    assert details is not None
    assert details.get("ok") is True


def test_domain_pack_filters_never_empty_all():
    hits = [
        {"doc_type": "sample", "relative_path": "a.pdf", "score": 0.9},
        {"doc_type": "sample", "relative_path": "b.pdf", "score": 0.8},
    ]
    out = _apply_domain_pack_filters(
        hits, excluded_doc_types=["sample"], path_ban_substrings=None
    )
    # Would exclude all → safety keeps originals
    assert len(out) == 2


def test_domain_pack_filters_soft_exclude():
    hits = [
        {"doc_type": "sample", "relative_path": "a.pdf", "score": 0.9},
        {"doc_type": "statute", "relative_path": "b.pdf", "score": 0.8},
    ]
    out = _apply_domain_pack_filters(
        hits, excluded_doc_types=["sample"], path_ban_substrings=None
    )
    assert len(out) == 1
    assert out[0]["doc_type"] == "statute"


def test_route_classifier_unchanged_with_domain_context(registry: DomainRegistry):
    q = "Calculate GST at 18% on 50000"
    route = classify_query(q, use_llm=False)
    ctx = build_domain_context(q, registry=registry)
    assert route == "calculation"
    # Domain may resolve to gst/gstr3b or similar; must not change route.
    assert route == classify_query(q, use_llm=False)
    assert isinstance(ctx, DomainContext)


def test_answer_question_includes_domain_context_conversational():
    from app.chat.orchestrate import answer_question

    with patch("app.chat.orchestrate.answer_conversational") as conv:
        conv.return_value = {
            "answer": "Hi!",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "conversational",
            "answer_source": "conversational",
            "confidence": "high",
            "warnings": [],
        }
        result = answer_question("hello", limit=3, debug=False)
    assert "domain_context" in result
    assert result["domain_context"]["resolution_status"] == "unknown"
    assert result["route"] == "conversational"


def test_answer_question_professional_passes_domain_addon():
    from app.chat.orchestrate import answer_question

    with patch("app.chat.orchestrate.answer_professional") as prof, patch(
        "app.chat.orchestrate.classify_query", return_value="professional"
    ):
        prof.return_value = {
            "answer": "ITC explanation",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "professional",
            "answer_source": "professional",
            "confidence": "medium",
            "warnings": [],
        }
        # Avoid firm force path / retrieval
        with patch("app.chat.orchestrate.is_itc_topic", return_value=False), patch(
            "app.chat.orchestrate.is_banking_audit_topic", return_value=False
        ):
            result = answer_question(
                "Explain depreciation using the straight-line method concept.",
                limit=3,
            )
        assert prof.called
        kwargs = prof.call_args.kwargs
        assert kwargs.get("domain_prompt_addon")
        assert result["domain_context"]["domain_id"] == "accounting"
        assert result["domain_context"]["topic_id"] == "depreciation"


def test_main_chat_projects_domain_context():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    with patch("app.main.answer_question") as aq:
        aq.return_value = {
            "answer": "ok",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "conversational",
            "answer_source": "conversational",
            "route": "conversational",
            "confidence": "high",
            "warnings": [],
            "hit_count": 0,
            "hits": [],
            "usage": {},
            "latency_ms": 1,
            "retrieval_skipped": True,
            "domain_context": {
                "domain_id": None,
                "resolution_status": "unknown",
            },
        }
        resp = client.post(
            "/chat",
            json={"question": "hello", "dry_run": False, "limit": 3},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert "answer" in body
    assert "route" in body
    assert body.get("domain_context", {}).get("resolution_status") == "unknown"


def test_unsupported_metadata_filters_recorded(registry: DomainRegistry):
    # Inject a temporary topic with metadata_filters via mock get_topic
    from app.domain_intelligence.schemas import DomainTopic, RetrievalHints

    fake = DomainTopic(
        id="itc",
        name="ITC",
        retrieval_hints=RetrievalHints(
            search_terms=["ITC"],
            preferred_doc_types=["statute"],
            metadata_filters={"unknown_field": "x"},
        ),
        answer_template="Issue; Conclusion",
        checklist_ids=[],
        calculation_handlers=[],
    )
    with patch.object(registry, "get_topic", return_value=fake), patch(
        "app.domain_intelligence.pipeline.resolve_domain_topic",
        return_value=DomainResolution(
            domain_id="gst",
            domain_name="GST",
            topic_id="itc",
            topic_name="ITC",
            confidence=0.9,
            resolution_status="resolved",
            resolution_reason="test",
        ),
    ):
        ctx = build_domain_context("Explain ITC", registry=registry)
    assert any("unsupported_metadata_filter:unknown_field" in d for d in ctx.diagnostics)
    assert "unknown_field" in ctx.applied_retrieval_hints.ignored_metadata_filters


def test_missing_checklist_diagnostic(registry: DomainRegistry):
    from app.domain_intelligence.schemas import DomainTopic, RetrievalHints
    from app.domain_intelligence.loader import DomainPackError

    fake = DomainTopic(
        id="itc",
        name="ITC",
        retrieval_hints=RetrievalHints(),
        answer_template="x",
        checklist_ids=["does_not_exist_checklist"],
        calculation_handlers=[],
    )
    with patch.object(registry, "get_topic", return_value=fake), patch.object(
        registry, "get_checklist", side_effect=DomainPackError("missing")
    ), patch(
        "app.domain_intelligence.pipeline.resolve_domain_topic",
        return_value=DomainResolution(
            domain_id="gst",
            domain_name="GST",
            topic_id="itc",
            topic_name="ITC",
            confidence=0.9,
            resolution_status="resolved",
            resolution_reason="test",
        ),
    ):
        ctx = build_domain_context("Explain ITC", registry=registry)
    assert any("missing_checklist:does_not_exist_checklist" in d for d in ctx.diagnostics)
