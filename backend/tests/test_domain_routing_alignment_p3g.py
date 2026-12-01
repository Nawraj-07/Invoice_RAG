"""P3-G: align conversation classification, legal clarify, and domain routing."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from app.chat.followup import classify_conversation_turn, compose_retrieval_query
from app.chat.legal_ref_clarify import resolve_legal_reference
from app.chat.orchestrate import answer_question
from app.chat.router import classify_query
from app.core.config import settings
from app.domain_intelligence.pipeline import build_domain_context
from app.domain_intelligence.resolver import resolve_domain_topic


GST_HIST = [
    {"role": "user", "content": "Explain ITC under CGST Section 16."},
    {"role": "assistant", "content": "CGST Section 16 lists ITC eligibility."},
]

IT_HIST = [
    {
        "role": "user",
        "content": "When is tax audit under Section 44AB required?",
    },
    {"role": "assistant", "content": "Section 44AB applies above turnover thresholds."},
]

BOTH_HIST = GST_HIST + [
    {"role": "user", "content": "Also explain Income Tax Form 16."},
    {"role": "assistant", "content": "Form 16 is the TDS certificate."},
]

MIX_HIST = IT_HIST + [
    {"role": "user", "content": "Explain EMI formula briefly."},
    {"role": "assistant", "content": "EMI uses reducing-balance formula."},
]


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    monkeypatch.setattr(settings, "DOMAIN_INTELLIGENCE_ENABLED", True)
    monkeypatch.setattr(settings, "CLARIFICATION_ENABLED", False)
    monkeypatch.setattr(settings, "DOMAIN_RETRIEVAL_HINTS_ENABLED", True)


def _aligned(question: str, history: list[dict]):
    cls = classify_conversation_turn(question, history)
    ant = cls.antecedent.content if cls.antecedent else None
    dom = resolve_domain_topic(
        question,
        history=history,
        conversation_label=cls.label,
        conversation_confidence=cls.confidence,
        antecedent_text=ant,
    )
    legal = resolve_legal_reference(question, history)
    retrieval, _ = compose_retrieval_query(question, history)
    return cls, dom, legal, retrieval


# --- Cross-domain scenarios --------------------------------------------------


def test_1_gst_to_explicit_income_tax(offline):
    q = "When is tax audit under Section 44AB required?"
    cls, dom, legal, retrieval = _aligned(q, GST_HIST)
    assert cls.label == "new"
    assert cls.antecedent is None
    assert "CGST" not in retrieval and "ITC" not in retrieval
    assert dom.domain_id == "income_tax"
    assert not legal.requires_clarification()


def test_1b_short_what_about_44ab_is_domain_switch(offline):
    q = "What about 44AB?"
    cls, dom, legal, retrieval = _aligned(q, GST_HIST)
    assert cls.label == "new"
    assert cls.reason == "explicit_domain_switch"
    assert retrieval == q
    assert dom.domain_id == "income_tax"
    assert "ITC" not in retrieval


def test_2_income_tax_to_explicit_gst(offline):
    q = "Explain ITC blocked credits under GST Section 17(5)."
    cls, dom, _legal, retrieval = _aligned(q, IT_HIST)
    assert cls.label == "new"
    assert "44AB" not in retrieval
    assert dom.domain_id == "gst"


def test_3_gst_to_emi_calculation(offline):
    q = "Calculate EMI principal 1000000 rate 10% tenure months 60"
    cls, dom, legal, _retrieval = _aligned(q, GST_HIST)
    assert cls.label == "new"
    assert dom.domain_id in {None, "gst"} or dom.resolution_status in {
        "unknown",
        "domain_only",
        "resolved",
    }
    # Calc path must remain available; legal gate not required.
    assert not legal.requires_clarification()
    route = classify_query(q, use_llm=False)
    assert route == "calculation"


def test_4_gst_to_company_law(offline):
    q = "Who appoints the first statutory auditor under Section 139(6)?"
    cls, dom, _legal, retrieval = _aligned(q, GST_HIST)
    assert cls.label == "new"
    assert "ITC" not in retrieval
    assert dom.domain_id == "company_law"


def test_5_topic_return_to_income_tax(offline):
    q = "Going back to my earlier tax audit question, what is the 44AB threshold?"
    cls, dom, _legal, retrieval = _aligned(q, MIX_HIST)
    assert cls.label == "topic_return"
    assert cls.confidence == "high"
    assert cls.antecedent is not None
    assert "44AB" in (cls.antecedent.content or "")
    assert "44AB" in retrieval
    assert "EMI" not in retrieval
    assert dom.domain_id == "income_tax"


def test_6_related_independent_no_history_in_retrieval(offline):
    q = "What is the GSTR-3B due date?"
    cls, dom, _legal, retrieval = _aligned(q, GST_HIST)
    assert cls.label == "related_independent"
    assert retrieval == q
    assert "Section 16" not in retrieval
    # Domain may be gst from the current question alone — not via rewrite.
    assert dom.domain_id == "gst"
    assert "(follow_up_context)" not in " ".join(dom.matched_keywords)


def test_7_gst_and_it_bare_section16_legal_clarifies(offline):
    q = "What does Section 16 say?"
    cls, _dom, legal, retrieval = _aligned(q, BOTH_HIST)
    assert legal.requires_clarification()
    assert legal.status in {"ambiguous", "insufficient"}
    assert retrieval == q or "Section 16" in retrieval


def test_8_empty_history_explicit_cgst(offline):
    q = "Explain Section 16 of the CGST Act."
    cls, dom, legal, retrieval = _aligned(q, [])
    assert cls.label == "new"
    assert not legal.requires_clarification()
    assert legal.status == "resolved"
    assert dom.domain_id == "gst"
    assert retrieval == q


def test_9_gst_to_writing_suppresses_retrieval_hints(offline):
    q = "Help me write a professional email to a client about meeting schedule."
    cls = classify_conversation_turn(q, GST_HIST)
    assert cls.label == "new"
    route = classify_query(q, use_llm=False)
    assert route == "writing"
    ctx = build_domain_context(
        q,
        history=GST_HIST,
        enabled=True,
        conversation_label=cls.label,
        conversation_confidence=cls.confidence,
        suppress_retrieval_hints=True,
    )
    assert ctx.applied_retrieval_hints.applied is False
    assert ctx.applied_retrieval_hints.force_firm_retrieve is False


def test_10_hinglish_explicit_income_tax_switch(offline):
    q = "Ab income tax Form 16 download kaise kare?"
    cls, dom, _legal, retrieval = _aligned(q, GST_HIST)
    assert cls.label == "new"
    assert "ITC" not in retrieval
    assert dom.domain_id == "income_tax"


# --- Orchestration proofs ----------------------------------------------------


def test_orchestrate_legal_clarify_before_retrieval(offline):
    with patch("app.chat.orchestrate.search_chunks") as search_chunks, patch(
        "app.chat.orchestrate.answer_professional"
    ) as answer_professional, patch(
        "app.chat.orchestrate.answer_firm_documents"
    ) as answer_firm:
        result = answer_question(
            "What does Section 16 say?",
            history=BOTH_HIST,
            debug=True,
        )
    search_chunks.assert_not_called()
    answer_professional.assert_not_called()
    answer_firm.assert_not_called()
    assert result["answer_source"] == "clarification"
    assert result["retrieval_skipped"] is True


def test_orchestrate_explicit_switch_keeps_original_query(offline):
    captured: dict = {}

    def fake_answer(question, **kwargs):
        captured["question"] = question
        return {
            "answer": "ok",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "professional",
            "answer_source": "professional",
            "confidence": "high",
            "warnings": [],
        }

    with patch(
        "app.chat.orchestrate.classify_query", return_value="professional"
    ), patch(
        "app.chat.orchestrate.answer_professional", side_effect=fake_answer
    ), patch(
        "app.chat.orchestrate.answer_general_knowledge", side_effect=fake_answer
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
    ), patch("app.chat.orchestrate.search_chunks", return_value=[]):
        result = answer_question(
            "What about 44AB?",
            history=GST_HIST,
            debug=True,
        )

    assert captured["question"] == "What about 44AB?"
    assert result["debug"]["original_query"] == "What about 44AB?"
    assert result["debug"]["conversation_label"] == "new"
    assert result["answer_source"] != "clarification"


def test_orchestrate_calc_unaffected(offline):
    with patch("app.chat.orchestrate.search_chunks") as search_chunks:
        result = answer_question(
            "Calculate GST at 18% on 10000",
            history=GST_HIST,
        )
    search_chunks.assert_not_called()
    assert result["answer_source"] == "calculated"


def test_legacy_resolver_followup_without_classification(offline):
    """Callers that omit conversation labels keep prior boost behavior."""
    follow = resolve_domain_topic(
        "What about blocked credits?", history=GST_HIST
    )
    assert follow.domain_id == "gst"
    changed = resolve_domain_topic(
        "When is tax audit under section 44AB applicable?",
        history=GST_HIST,
    )
    assert changed.domain_id == "income_tax"
