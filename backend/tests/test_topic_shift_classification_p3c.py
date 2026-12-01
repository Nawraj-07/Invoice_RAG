"""P3-C: topic-shift / return classification — offline, no OpenAI."""

from __future__ import annotations

from app.chat.followup import (
    classify_conversation_turn,
    looks_like_followup,
    rewrite_followup_for_retrieval,
    select_antecedent,
)
from app.core.config import settings


def _cfg(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")


ITC_ACTIVE = [
    {"role": "user", "content": "Explain ITC under Section 16."},
    {"role": "assistant", "content": "Section 16 sets ITC eligibility conditions."},
]


def test_label_followup_immediate(monkeypatch):
    _cfg(monkeypatch)
    q = "What about blocked credits?"
    result = classify_conversation_turn(q, ITC_ACTIVE)
    assert result.label == "followup"
    assert result.confidence == "high"
    assert result.antecedent is not None
    assert looks_like_followup(q, ITC_ACTIVE) is True
    assert "follow-up" in rewrite_followup_for_retrieval(q, ITC_ACTIVE)


def test_label_new_unrelated(monkeypatch):
    _cfg(monkeypatch)
    q = "Show EMI formula steps"
    result = classify_conversation_turn(q, ITC_ACTIVE)
    assert result.label == "new"
    assert looks_like_followup(q, ITC_ACTIVE) is False
    assert rewrite_followup_for_retrieval(q, ITC_ACTIVE) == q


def test_label_related_independent(monkeypatch):
    _cfg(monkeypatch)
    q = "What is the GSTR-3B due date?"
    result = classify_conversation_turn(q, ITC_ACTIVE)
    assert result.label == "related_independent"
    assert looks_like_followup(q, ITC_ACTIVE) is False
    assert rewrite_followup_for_retrieval(q, ITC_ACTIVE) == q


def test_label_topic_return(monkeypatch):
    _cfg(monkeypatch)
    hist = ITC_ACTIVE + [
        {"role": "user", "content": "Explain EMI."},
        {"role": "assistant", "content": "EMI is the equated monthly installment."},
    ]
    q = "Going back to my earlier ITC question, explain blocked credits."
    result = classify_conversation_turn(q, hist)
    assert result.label == "topic_return"
    assert result.confidence == "high"
    rewritten = rewrite_followup_for_retrieval(q, hist)
    assert "EMI" not in rewritten
    assert "ITC" in rewritten or "Section 16" in rewritten


def test_hindi_hinglish_topic_return(monkeypatch):
    _cfg(monkeypatch)
    hist = ITC_ACTIVE + [
        {"role": "user", "content": "EMI samjhao."},
        {"role": "assistant", "content": "EMI formula bataya."},
    ]
    q = "Pehle wale ITC pe wapas jao, blocked credits batao."
    result = classify_conversation_turn(q, hist)
    assert result.label == "topic_return"
    assert result.confidence == "high"
    out = rewrite_followup_for_retrieval(q, hist)
    assert "follow-up" in out
    assert "ITC" in out or "Section 16" in out


def test_older_topic_followup_still_classified(monkeypatch):
    _cfg(monkeypatch)
    hist = [
        {"role": "user", "content": "Explain ITC under Section 16."},
        {
            "role": "assistant",
            "content": "ITC under Section 16 and the 180-day rule under Rule 37.",
        },
        {"role": "user", "content": "Show me the EMI calculation formula."},
        {"role": "assistant", "content": "EMI formula explanation."},
    ]
    q = "What about the 180-day rule again?"
    result = classify_conversation_turn(q, hist)
    assert result.label == "followup"
    assert result.confidence == "high"
    rewritten = rewrite_followup_for_retrieval(q, hist)
    assert "EMI" not in rewritten
    assert "180" in rewritten


def test_ambiguous_form16_section16_is_new_not_rewrite(monkeypatch):
    _cfg(monkeypatch)
    hist = [
        {"role": "user", "content": "How do I download Form 16 for TDS?"},
        {"role": "assistant", "content": "Form 16 is available from TRACES."},
    ]
    q = "Section 16?"
    result = classify_conversation_turn(q, hist)
    assert result.label == "new"
    assert rewrite_followup_for_retrieval(q, hist) == q
    assert "Form 16" not in rewrite_followup_for_retrieval(q, hist)


def test_gst_section16_remains_followup(monkeypatch):
    _cfg(monkeypatch)
    hist = [
        {"role": "user", "content": "Explain GST ITC under CGST Section 16."},
        {"role": "assistant", "content": "CGST Section 16 lists ITC eligibility."},
    ]
    q = "Section 16?"
    result = classify_conversation_turn(q, hist)
    assert result.label == "followup"
    assert "CGST Section 16" in rewrite_followup_for_retrieval(q, hist)


def test_no_history_is_new(monkeypatch):
    _cfg(monkeypatch)
    for q in ("What about it?", "Uske baare mein batao.", "Section 16?"):
        result = classify_conversation_turn(q, [])
        assert result.label == "new", q
        assert result.antecedent is None
        assert rewrite_followup_for_retrieval(q, []) == q


def test_generic_number_does_not_force_related_or_followup(monkeypatch):
    _cfg(monkeypatch)
    hist = [
        {"role": "user", "content": "Our office has 16 employees in Mumbai."},
        {"role": "assistant", "content": "Noted headcount of 16."},
    ]
    q = "Explain board meeting quorum under Companies Act."
    result = classify_conversation_turn(q, hist)
    assert result.label == "new"
    assert rewrite_followup_for_retrieval(q, hist) == q


def test_p3b_assistant_antecedent_still_followup(monkeypatch):
    _cfg(monkeypatch)
    hist = [
        {"role": "user", "content": "When is tax audit applicable?"},
        {
            "role": "assistant",
            "content": (
                "Tax audit under Section 44AB applies above turnover thresholds of "
                "Rs 1 crore / 10 crore depending on cash receipts."
            ),
        },
    ]
    q = "What was the threshold you mentioned?"
    result = classify_conversation_turn(q, hist)
    assert result.label == "followup"
    assert result.confidence == "high"
    decision = select_antecedent(q, hist)
    assert decision.confidence == "high"
    assert "1 crore" in rewrite_followup_for_retrieval(q, hist).lower() or "44ab" in (
        rewrite_followup_for_retrieval(q, hist).lower()
    )


def test_uncertain_classification_keeps_original_query(monkeypatch):
    _cfg(monkeypatch)
    hist = [
        {"role": "user", "content": "Tell me about depreciation methods."},
        {"role": "assistant", "content": "SLM and WDV are common."},
    ]
    q = "Company law board meeting quorum?"
    result = classify_conversation_turn(q, hist)
    assert result.label == "new"
    assert rewrite_followup_for_retrieval(q, hist) == q
