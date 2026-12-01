"""P3-F: ambiguous legal-reference clarification (offline, no OpenAI)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from app.chat.followup import classify_conversation_turn, compose_retrieval_query
from app.chat.legal_ref_clarify import (
    legal_clarification_response,
    resolve_legal_reference,
)
from app.chat.orchestrate import answer_question
from app.core.config import settings


FORM16_HIST = [
    {"role": "user", "content": "How do I download Form 16 for TDS?"},
    {"role": "assistant", "content": "Form 16 is available from TRACES."},
]

GST_HIST = [
    {"role": "user", "content": "Explain GST ITC under CGST Section 16."},
    {
        "role": "assistant",
        "content": "CGST Section 16 lists ITC eligibility conditions.",
    },
]

BOTH_HIST = GST_HIST + [
    {"role": "user", "content": "Also explain Income Tax Form 16."},
    {"role": "assistant", "content": "Form 16 is the TDS certificate."},
]


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    monkeypatch.setattr(settings, "DOMAIN_INTELLIGENCE_ENABLED", False)
    monkeypatch.setattr(settings, "CLARIFICATION_ENABLED", False)


# --- Unit: resolve_legal_reference -------------------------------------------


def test_example_a_form16_does_not_assume_gst():
    r = resolve_legal_reference("Section 16?", FORM16_HIST)
    assert r.status == "insufficient"
    assert r.requires_clarification()
    assert r.resolved_act is None
    assert "Form 16" in (r.message or "")
    assert "CGST" not in (r.message or "")


def test_example_b_gst_antecedent_resolves():
    r = resolve_legal_reference("Section 16?", GST_HIST)
    assert r.status == "resolved"
    assert r.resolved_act == "CGST Act"
    assert legal_clarification_response(r) is None


def test_example_c_empty_history_asks_act():
    r = resolve_legal_reference("Section 16?", [])
    assert r.status == "insufficient"
    assert "Act" in (r.message or "") or "law" in (r.message or "").lower()
    assert r.candidate_acts == ()


def test_example_d_competing_gst_and_income_tax():
    r = resolve_legal_reference("What does Section 16 say?", BOTH_HIST)
    assert r.status == "ambiguous"
    assert "CGST Act" in r.candidate_acts
    assert any("Income Tax" in c for c in r.candidate_acts)
    # Do not invent Companies Act when absent from history.
    assert not any("Companies" in c for c in r.candidate_acts)


def test_example_e_explicit_cgst_no_clarification():
    r = resolve_legal_reference("Explain Section 16 of the CGST Act.", [])
    assert r.status == "resolved"
    assert r.resolved_act == "CGST Act"
    assert legal_clarification_response(r) is None


@pytest.mark.parametrize(
    "question,history,expect_clarify,expect_lang_token",
    [
        ("Section 16 kis Act ka hai?", [], True, "Act"),
        ("Section 16 ka provision batao.", GST_HIST, False, None),
        ("धारा 16 किस कानून की है?", [], True, "धारा"),
        ("Form 16 ke context mein Section 16?", FORM16_HIST, True, "Form"),
        ("GST wale Section 16 ko explain karo.", [], False, None),
    ],
)
def test_multilingual_legal_clarify(
    question, history, expect_clarify, expect_lang_token
):
    r = resolve_legal_reference(question, history)
    payload = legal_clarification_response(r)
    assert (payload is not None) is expect_clarify
    if expect_clarify and expect_lang_token:
        assert expect_lang_token in (r.message or "")


def test_api_contract_fields():
    r = resolve_legal_reference("Section 16?", [])
    d = r.to_api_dict()
    assert d["status"] == "insufficient"
    assert d["requires_clarification"] is True
    assert d["ref_kind"] == "section"
    assert d["ref_id"] == "16"
    payload = legal_clarification_response(r)
    assert payload["answer_type"] == "clarification"
    assert payload["answer_source"] == "clarification"
    assert payload["grounded"] is False


# --- Orchestration: skip retrieval / answers ---------------------------------


def test_orchestrate_ambiguous_skips_retrieval_and_answers(offline):
    with patch("app.chat.orchestrate.search_chunks") as search_chunks, patch(
        "app.chat.orchestrate.answer_professional"
    ) as answer_professional, patch(
        "app.chat.orchestrate.answer_firm_documents"
    ) as answer_firm, patch(
        "app.chat.orchestrate.answer_general_knowledge"
    ) as answer_gk, patch(
        "app.chat.orchestrate.web_search"
    ) as web_search:
        result = answer_question(
            "Section 16?",
            history=[],
            debug=True,
        )

    search_chunks.assert_not_called()
    answer_professional.assert_not_called()
    answer_firm.assert_not_called()
    answer_gk.assert_not_called()
    web_search.assert_not_called()
    assert result["answer_source"] == "clarification"
    assert result["answer_type"] == "clarification"
    assert result["retrieval_skipped"] is True
    assert result["usage"]["llm_calls"] == 0
    assert result["usage"]["embed_calls"] == 0
    assert "legal_reference_clarification_required" in result["warnings"]
    assert result["debug"]["original_query"] == "Section 16?"
    assert result.get("calculation_details") in (None, {})


def test_orchestrate_form16_context_clarifies(offline):
    with patch("app.chat.orchestrate.search_chunks") as search_chunks, patch(
        "app.chat.orchestrate.answer_professional"
    ) as answer_professional:
        result = answer_question("Section 16?", history=FORM16_HIST)

    search_chunks.assert_not_called()
    answer_professional.assert_not_called()
    assert result["answer_source"] == "clarification"
    assert "Form 16" in result["answer"]


def test_orchestrate_gst_context_proceeds_without_clarification(offline):
    with patch(
        "app.chat.orchestrate.classify_query", return_value="professional"
    ), patch(
        "app.chat.orchestrate.answer_professional",
        return_value={
            "answer": "CGST Section 16 ITC",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "professional",
            "answer_source": "professional",
            "confidence": "high",
            "warnings": [],
        },
    ), patch(
        "app.chat.orchestrate.answer_general_knowledge",
        return_value={
            "answer": "CGST Section 16 ITC",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "general_knowledge",
            "answer_source": "general_knowledge",
            "confidence": "medium",
            "warnings": [],
        },
    ), patch(
        "app.chat.orchestrate.answer_firm_documents",
        return_value={
            "answer": "insufficient",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "firm_documents",
            "answer_source": "firm_documents",
            "confidence": "low",
            "warnings": [],
        },
    ), patch(
        "app.chat.orchestrate.search_chunks", return_value=[]
    ):
        result = answer_question("Section 16?", history=GST_HIST)

    assert result["answer_source"] != "clarification"
    assert "legal_reference_clarification_required" not in (
        result.get("warnings") or []
    )


def test_orchestrate_explicit_cgst_not_clarification(offline):
    with patch(
        "app.chat.orchestrate.classify_query", return_value="professional"
    ), patch(
        "app.chat.orchestrate.answer_professional",
        return_value={
            "answer": "ok",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "professional",
            "answer_source": "professional",
            "confidence": "high",
            "warnings": [],
        },
    ), patch(
        "app.chat.orchestrate.answer_general_knowledge",
        return_value={
            "answer": "ok",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "general_knowledge",
            "answer_source": "general_knowledge",
            "confidence": "medium",
            "warnings": [],
        },
    ), patch(
        "app.chat.orchestrate.answer_firm_documents",
        return_value={
            "answer": "insufficient",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "firm_documents",
            "answer_source": "firm_documents",
            "confidence": "low",
            "warnings": [],
        },
    ), patch(
        "app.chat.orchestrate.search_chunks", return_value=[]
    ):
        result = answer_question("Explain Section 16 of the CGST Act.")

    assert result["answer_source"] != "clarification"
    assert "legal_reference_clarification_required" not in (
        result.get("warnings") or []
    )


def test_orchestrate_calc_unaffected(offline):
    with patch("app.chat.orchestrate.search_chunks") as search_chunks:
        result = answer_question("Calculate GST at 18% on 10000")
    search_chunks.assert_not_called()
    assert result["answer_source"] == "calculated"
    assert result["calculation_details"]["result"] == "1800.00"


# --- P3-B/C/D intact ---------------------------------------------------------


def test_p3c_classification_unchanged_for_form16_section16(offline):
    cls = classify_conversation_turn("Section 16?", FORM16_HIST)
    assert cls.reason == "ambiguous_section_no_safe_antecedent"
    assert cls.label == "new"


def test_p3d_original_query_preserved_on_clarify(offline):
    with patch("app.chat.orchestrate.search_chunks"), patch(
        "app.chat.orchestrate.answer_professional"
    ):
        result = answer_question(
            "धारा 16 किस कानून की है?",
            history=[],
            debug=True,
        )
    assert result["debug"]["original_query"] == "धारा 16 किस कानून की है?"
    assert result["answer_source"] == "clarification"


def test_p3b_gst_rewrite_still_composes(offline):
    retrieval, cls = compose_retrieval_query("Section 16?", GST_HIST)
    assert cls.label == "followup"
    assert "CGST Section 16" in retrieval or "Section 16" in retrieval
