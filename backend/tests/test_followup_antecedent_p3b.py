"""P3-B: multi-turn antecedent selection regressions (offline, no OpenAI)."""

from __future__ import annotations

from app.chat.followup import (
    looks_like_followup,
    rewrite_followup_for_retrieval,
    select_antecedent,
)
from app.core.config import settings


def test_immediate_followup_still_rewrites(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    hist = [{"role": "user", "content": "Explain ITC under section 16"}]
    out = rewrite_followup_for_retrieval("what about 180 days?", hist)
    assert "follow-up" in out
    assert "section 16" in out.lower() or "ITC" in out
    assert "180" in out


def test_unrelated_short_remains_independent(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    hist = [
        {"role": "user", "content": "Explain ITC eligibility under GST Section 16."},
        {"role": "assistant", "content": "Section 16 requires invoice possession."},
    ]
    q = "Show EMI formula steps"
    assert looks_like_followup(q, hist) is False
    assert rewrite_followup_for_retrieval(q, hist) == q


def test_generic_shared_number_does_not_force_older_topic(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    hist = [
        {"role": "user", "content": "Our office has 16 employees in Mumbai."},
        {"role": "assistant", "content": "Noted headcount of 16."},
        {"role": "user", "content": "Explain EMI formula."},
        {"role": "assistant", "content": "EMI formula explanation."},
    ]
    # Bare overlap on "16" must not yank context to headcount.
    q = "What about tenure n in that formula?"
    rewritten = rewrite_followup_for_retrieval(q, hist)
    assert "employees" not in rewritten.lower()
    assert "headcount" not in rewritten.lower()


def test_empty_history_never_creates_antecedent(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    decision = select_antecedent("What about the 180-day rule?", [])
    assert decision.confidence == "low"
    assert decision.content is None
    assert rewrite_followup_for_retrieval("What about it?", []) == "What about it?"


def test_medium_confidence_does_not_aggressively_rewrite(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    # Weak overlap, no linguistic cue, no distinctive shared ref.
    hist = [
        {"role": "user", "content": "Tell me about depreciation methods."},
        {"role": "assistant", "content": "SLM and WDV are common methods."},
    ]
    q = "Company law board meeting quorum?"
    assert looks_like_followup(q, hist) is False
    assert rewrite_followup_for_retrieval(q, hist) == q


def test_hindi_hinglish_followups_still_work(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    hist = [
        {"role": "user", "content": "Explain GST ITC claim conditions."},
        {"role": "assistant", "content": "Invoice aur supplier compliance."},
    ]
    for q in (
        "Uske baare mein aur batao.",
        "Aur 180 days rule kya hai?",
        "उस limit की calculation कैसे होगी?",
    ):
        assert looks_like_followup(q, hist) is True, q
        out = rewrite_followup_for_retrieval(q, hist)
        assert "follow-up" in out
        assert "GST ITC" in out
