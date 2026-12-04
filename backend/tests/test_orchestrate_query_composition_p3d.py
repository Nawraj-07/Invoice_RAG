"""P3-D: multilingual translation + conversational rewrite composition (offline)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from app.chat.followup import compose_retrieval_query, classify_conversation_turn
from app.chat.language import detect_language
from app.core.config import settings


@pytest.fixture
def deterministic(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    monkeypatch.setattr(settings, "QUERY_TRANSLATE_ENABLED", True)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")


ITC_HIST = [
    {"role": "user", "content": "Explain ITC under GST Section 16."},
    {
        "role": "assistant",
        "content": "Section 16 ITC conditions including Rule 37 and 180-day payment.",
    },
]

RULE37_HIST = [
    {"role": "user", "content": "Explain Rule 37 and ITC reversal."},
    {"role": "assistant", "content": "Rule 37 covers ITC reversal on non-payment."},
]

SECTION_44AB_HIST = [
    {"role": "user", "content": "When is tax audit under Section 44AB required?"},
    {
        "role": "assistant",
        "content": (
            "Tax audit under Section 44AB applies above turnover thresholds of "
            "Rs 1 crore / 10 crore depending on cash receipts."
        ),
    },
]


def test_english_followup_uses_antecedent(deterministic):
    q = "What about blocked credits?"
    retrieval, cls = compose_retrieval_query(q, ITC_HIST, normalized_query=q)
    assert cls.label == "followup"
    assert "Section 16" in retrieval or "ITC" in retrieval
    assert "blocked" in retrieval.lower()
    assert " — follow-up: " in retrieval


def test_hindi_followup_composes_normalized_tail(deterministic):
    q = "उसके बारे में और बताओ।"
    assert detect_language(q) == "hi"
    normalized = "Please explain more about it."
    retrieval, cls = compose_retrieval_query(
        q, ITC_HIST, normalized_query=normalized
    )
    assert cls.label in {"followup", "topic_return"}
    assert cls.confidence == "high"
    assert "Section 16" in retrieval or "ITC" in retrieval
    assert normalized in retrieval
    assert q not in retrieval.split(" — follow-up: ", 1)[-1]
    # Original remains available to caller — composition does not erase it.
    assert q == "उसके बारे में और बताओ।"


def test_hinglish_preserves_rule37_180_days(deterministic):
    q = "Aur 180 days rule ka kya impact hai?"
    retrieval, cls = compose_retrieval_query(q, RULE37_HIST, normalized_query=q)
    assert cls.label == "followup"
    assert "Rule 37" in retrieval or "ITC" in retrieval
    assert "180" in retrieval


def test_assistant_side_threshold_reference(deterministic):
    q = "What about the threshold you mentioned?"
    retrieval, cls = compose_retrieval_query(q, SECTION_44AB_HIST, normalized_query=q)
    assert cls.label == "followup"
    assert "44AB" in retrieval or "1 crore" in retrieval.lower()
    assert "threshold" in retrieval.lower()


def test_related_independent_gets_no_historical_context(deterministic):
    q = "What is the GSTR-3B due date?"
    retrieval, cls = compose_retrieval_query(q, ITC_HIST, normalized_query=q)
    assert cls.label == "related_independent"
    assert retrieval == q
    assert "Section 16" not in retrieval
    assert "follow-up" not in retrieval


def test_new_question_gets_no_historical_context(deterministic):
    q = "Show EMI formula steps"
    retrieval, cls = compose_retrieval_query(q, ITC_HIST, normalized_query=q)
    assert cls.label == "new"
    assert retrieval == q
    assert "ITC" not in retrieval


def test_topic_return_uses_older_antecedent(deterministic):
    hist = ITC_HIST + [
        {"role": "user", "content": "Explain EMI."},
        {"role": "assistant", "content": "EMI formula."},
    ]
    q = "Going back to my earlier ITC question, explain blocked credits."
    retrieval, cls = compose_retrieval_query(q, hist, normalized_query=q)
    assert cls.label == "topic_return"
    assert "EMI" not in retrieval
    assert "ITC" in retrieval or "Section 16" in retrieval


def test_ambiguous_form16_no_context(deterministic):
    hist = [
        {"role": "user", "content": "How do I download Form 16 for TDS?"},
        {"role": "assistant", "content": "Form 16 is available from TRACES."},
    ]
    q = "Section 16?"
    retrieval, cls = compose_retrieval_query(q, hist, normalized_query=q)
    assert cls.label == "new"
    assert retrieval == q
    assert "Form 16" not in retrieval


def test_empty_history_uses_normalized_only(deterministic):
    q = "उसके बारे में बताओ"
    normalized = "Tell me about it."
    retrieval, cls = compose_retrieval_query(q, [], normalized_query=normalized)
    assert cls.label == "new"
    assert retrieval == normalized


def test_legal_numeric_tokens_survive_composition(deterministic):
    hist = [
        {
            "role": "user",
            "content": (
                "Explain Section 44AB, Rule 37, 180 days, GSTR-2B and GST at 18%."
            ),
        },
        {"role": "assistant", "content": "Summarized those references."},
    ]
    q = "What about Rule 37 and the 180 days GSTR-2B check at 18%?"
    retrieval, cls = compose_retrieval_query(q, hist, normalized_query=q)
    assert cls.label == "followup"
    for token in ("44AB", "Rule 37", "180", "GSTR-2B", "18%"):
        assert token in retrieval, token


def test_answer_path_keeps_original_query_in_orchestrate(deterministic, monkeypatch):
    """answer_question must pass original_query into answer_* , not retrieval rewrite."""
    from app.chat import orchestrate as orch

    monkeypatch.setattr(settings, "DOMAIN_INTELLIGENCE_ENABLED", False)
    monkeypatch.setattr(settings, "CLARIFICATION_ENABLED", False)

    captured: dict = {}

    def fake_answer_professional(question, **kwargs):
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

    monkeypatch.setattr(orch, "classify_query", lambda *a, **k: orch.ROUTE_PROFESSIONAL)
    monkeypatch.setattr(orch, "answer_professional", fake_answer_professional)
    monkeypatch.setattr(orch, "build_domain_context", lambda *a, **k: type("D", (), {
        "resolution_status": "unknown",
        "confidence": 0.0,
        "domain_id": None,
        "applied_retrieval_hints": type("H", (), {"force_firm_retrieve": False})(),
        "preferred_calc_handler_names": [],
        "diagnostics": [],
        "to_api_dict": lambda self=None: {},
    })())

    original = "उसके बारे में और बताओ।"
    with patch(
        "app.chat.orchestrate.translate_query_to_english",
        return_value="Please explain more about it.",
    ):
        result = orch.answer_question(
            original,
            history=ITC_HIST,
            debug=True,
        )

    assert captured["question"] == original
    assert result["debug"]["original_query"] == original
    # Professional route without force-firm does not retrieve — paid translate is deferred.
    assert result["debug"]["normalized_query"] == original
    assert "follow-up" in result["debug"]["retrieval_query"]
    assert result["debug"]["conversation_label"] == "followup"


def test_translate_then_rewrite_order_does_not_drop_context(deterministic):
    q = "Aur GSTR-2B reconcile kaise kare for Rule 37?"
    normalized = "And how to reconcile GSTR-2B for Rule 37?"
    retrieval, cls = compose_retrieval_query(
        q, ITC_HIST, normalized_query=normalized
    )
    assert cls.label == "followup"
    assert "GSTR-2B" in retrieval
    assert "Rule 37" in retrieval
    assert normalized in retrieval or q in retrieval
