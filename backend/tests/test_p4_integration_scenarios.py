"""P4 critical-scenario validation (offline mocks; no live OpenAI)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from app.chat.calc_context import try_contextual_calculate
from app.chat.followup import classify_conversation_turn, compose_retrieval_query
from app.chat.legal_ref_clarify import resolve_legal_reference
from app.chat.orchestrate import answer_question
from app.chat.router import classify_query
from app.core.config import settings
from app.domain_intelligence.pipeline import build_domain_context


GST = [
    {"role": "user", "content": "Explain ITC under CGST Section 16."},
    {"role": "assistant", "content": "CGST Section 16 ITC eligibility."},
]
ITC_BLOCKED_HIST = GST + [
    {"role": "user", "content": "What about blocked credits?"},
    {"role": "assistant", "content": "Section 17(5) blocked credits."},
]
EMI_AFTER_GST = GST + [
    {"role": "user", "content": "Explain EMI formula."},
    {"role": "assistant", "content": "EMI reducing balance."},
]
IT = [
    {"role": "user", "content": "When is tax audit under Section 44AB required?"},
    {"role": "assistant", "content": "44AB thresholds."},
]
FORM16 = [
    {"role": "user", "content": "How do I download Form 16 for TDS?"},
    {"role": "assistant", "content": "Form 16 from TRACES."},
]
BOTH = GST + FORM16
GST_CALC = [
    {"role": "user", "content": "Calculate GST at 18% on 50000"},
    {"role": "assistant", "content": "GST = 9000"},
]
SI_CALC = [
    {"role": "user", "content": "simple interest on 100000 at 10% for 2 years"},
    {"role": "assistant", "content": "SI = 20000"},
]


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    monkeypatch.setattr(settings, "QUERY_TRANSLATE_ENABLED", True)
    monkeypatch.setattr(settings, "DOMAIN_INTELLIGENCE_ENABLED", True)
    monkeypatch.setattr(settings, "CLARIFICATION_ENABLED", False)
    monkeypatch.setattr(settings, "CHAT_CACHE_ENABLED", False)


def _cls_dom(q, hist):
    cls = classify_conversation_turn(q, hist)
    ant = cls.antecedent.content if cls.antecedent else None
    ctx = build_domain_context(
        q,
        history=hist,
        enabled=True,
        conversation_label=cls.label,
        conversation_confidence=cls.confidence,
        antecedent_text=ant,
        suppress_retrieval_hints=classify_query(q, use_llm=False)
        in {"writing", "conversational"},
    )
    retrieval, _ = compose_retrieval_query(q, hist)
    return cls, ctx, retrieval


# --- Continuity ----------------------------------------------------------------


def test_gst_itc_blocked_credits_followup(offline):
    cls, ctx, retrieval = _cls_dom("What about blocked credits?", GST)
    assert cls.label == "followup"
    assert cls.confidence == "high"
    assert ctx.domain_id == "gst"
    assert "Section 16" in retrieval or "ITC" in retrieval


def test_gst_emi_return_to_itc(offline):
    q = "Going back to my earlier ITC question, explain blocked credits."
    cls, ctx, retrieval = _cls_dom(q, EMI_AFTER_GST)
    assert cls.label == "topic_return"
    assert "EMI" not in retrieval
    assert ctx.domain_id == "gst"


def test_explicit_switches(offline):
    cls_it, ctx_it, ret_it = _cls_dom(
        "When is tax audit under Section 44AB required?", GST
    )
    assert cls_it.label == "new"
    assert "ITC" not in ret_it
    assert ctx_it.domain_id == "income_tax"

    cls_gst, ctx_gst, ret_gst = _cls_dom(
        "Explain ITC blocked credits under GST Section 17(5).", IT
    )
    assert cls_gst.label == "new"
    assert "44AB" not in ret_gst
    assert ctx_gst.domain_id == "gst"


def test_related_independent_and_company_law(offline):
    cls, _ctx, ret = _cls_dom("What is the GSTR-3B due date?", GST)
    assert cls.label == "related_independent"
    assert ret == "What is the GSTR-3B due date?"

    cls2, ctx2, ret2 = _cls_dom(
        "Who appoints the first statutory auditor under Section 139(6)?", GST
    )
    assert cls2.label == "new"
    assert "ITC" not in ret2
    assert ctx2.domain_id == "company_law"


# --- Legal ---------------------------------------------------------------------


def test_legal_matrix(offline):
    assert resolve_legal_reference("Section 16?", FORM16).requires_clarification()
    r_gst = resolve_legal_reference("Section 16?", GST)
    assert r_gst.status == "resolved" and r_gst.resolved_act == "CGST Act"
    assert resolve_legal_reference(
        "What does Section 16 say?", BOTH
    ).requires_clarification()
    r_ex = resolve_legal_reference("Explain Section 16 of the CGST Act.", [])
    assert r_ex.status == "resolved"
    assert resolve_legal_reference("Rule 37?", []).requires_clarification()
    assert resolve_legal_reference("Form 16?", []).requires_clarification()


# --- Multilingual --------------------------------------------------------------


def test_multilingual_followup_and_clarify(offline):
    q = "उसके बारे में और बताओ।"
    cls, _ctx, retrieval = _cls_dom(q, GST)
    assert cls.label in {"followup", "topic_return"}
    assert "Section 16" in retrieval or "ITC" in retrieval

    r = resolve_legal_reference("धारा 16 किस कानून की है?", [])
    assert r.requires_clarification()
    assert "धारा" in (r.message or "")

    cls_sw, ctx_sw, ret_sw = _cls_dom(
        "Ab income tax Form 16 download kaise kare?", GST
    )
    assert cls_sw.label == "new"
    assert ctx_sw.domain_id == "income_tax"
    assert "ITC" not in ret_sw


# --- Calculations --------------------------------------------------------------


def test_calc_context_matrix(offline):
    a = try_contextual_calculate("What if the amount is 75000 instead?", GST_CALC)
    assert a and a["inputs"]["base"] == "75000" and a["inputs"]["rate_percent"] == "18"
    b = try_contextual_calculate("What if the period is 3 years?", SI_CALC)
    assert b and b["inputs"]["time_years"] == "3"
    assert try_contextual_calculate("Calculate EMI on 1000000", GST_CALC) is None
    assert try_contextual_calculate("What about that amount?", GST_CALC) is None
    assert try_contextual_calculate(
        "What if the amount is 75000?",
        [{"role": "user", "content": "Calculate GST on 50000"}],
    ) is None


# --- Writing / general leak ----------------------------------------------------


def test_writing_after_gst_suppresses_hints(offline):
    q = "Help me write a professional email to a client about meeting schedule."
    assert classify_query(q, use_llm=False) == "writing"
    cls, ctx, _ret = _cls_dom(q, GST)
    assert cls.label == "new"
    assert ctx.applied_retrieval_hints.applied is False
    assert ctx.applied_retrieval_hints.force_firm_retrieve is False


# --- Orchestrate call counts ---------------------------------------------------


def test_clarification_skips_retrieval_and_answers(offline):
    with patch("app.chat.orchestrate.search_chunks") as sc, patch(
        "app.chat.orchestrate.answer_professional"
    ) as ap, patch(
        "app.chat.orchestrate.answer_firm_documents"
    ) as af, patch(
        "app.chat.orchestrate.answer_general_knowledge"
    ) as ag, patch(
        "app.chat.orchestrate.web_search"
    ) as ws:
        result = answer_question("Section 16?", history=BOTH, debug=True)
    sc.assert_not_called()
    ap.assert_not_called()
    af.assert_not_called()
    ag.assert_not_called()
    ws.assert_not_called()
    assert result["answer_source"] == "clarification"
    assert result["usage"]["embed_calls"] == 0
    assert result["usage"]["llm_calls"] == 0


def test_calc_skips_embed_and_retrieval(offline):
    with patch("app.chat.orchestrate.search_chunks") as sc, patch(
        "app.chat.orchestrate.web_search"
    ) as ws:
        result = answer_question(
            "What if the amount is 75000 instead?",
            history=GST_CALC,
            debug=True,
        )
    sc.assert_not_called()
    ws.assert_not_called()
    assert result["answer_source"] == "calculated"
    assert result["usage"]["embed_calls"] == 0
    assert result["usage"]["llm_calls"] == 0
    assert result["debug"]["original_query"] == (
        "What if the amount is 75000 instead?"
    )


def test_classify_conversation_once_per_compose(offline, monkeypatch):
    calls = {"n": 0}
    import app.chat.followup as followup

    original = followup.classify_conversation_turn

    def wrapped(*a, **k):
        calls["n"] += 1
        return original(*a, **k)

    monkeypatch.setattr(followup, "classify_conversation_turn", wrapped)
    compose_retrieval_query("What about blocked credits?", GST)
    assert calls["n"] == 1
