"""P1 conversation memory / follow-up accuracy — offline, no OpenAI credits."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.chat import memory as memory_mod
from app.chat.followup import looks_like_followup, rewrite_followup_for_retrieval
from app.chat.memory import (
    persist_turn,
    summarize_history_if_needed,
)
from app.chat.tokens import estimate_tokens, normalize_history
from app.core.config import settings


GST_HIST = [
    {
        "role": "user",
        "content": "Explain ITC eligibility under GST Section 16.",
    },
    {
        "role": "assistant",
        "content": "Section 16 requires invoice possession and receipt of goods.",
    },
]


@pytest.fixture(autouse=True)
def _clear_turn_dedupe():
    with memory_mod._turn_dedupe_lock:
        memory_mod._turn_dedupe_local.clear()
    memory_mod._turn_dedupe_redis = None
    memory_mod._turn_dedupe_redis_failed = True  # force process-local in tests
    yield
    with memory_mod._turn_dedupe_lock:
        memory_mod._turn_dedupe_local.clear()


# --- P1-A follow-up detection -------------------------------------------------


def test_short_unrelated_topic_change_not_followup(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    q = "Show EMI formula steps"
    assert looks_like_followup(q, GST_HIST) is False
    assert rewrite_followup_for_retrieval(q, GST_HIST) == q


def test_genuine_short_followups_still_detected(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)

    cases = [
        "What about the 180-day rule?",
        "what about it?",
        "And Rule 37?",
        "Can you explain it with an example?",
        "What if the amount is 75000 instead?",
    ]
    for q in cases:
        assert looks_like_followup(q, GST_HIST) is True, q
        out = rewrite_followup_for_retrieval(q, GST_HIST)
        assert out != q
        assert "follow-up" in out


def test_hindi_and_hinglish_followups(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)

    hi_hist = [
        {"role": "user", "content": "पेहला auditor कैसे appoint होता है?"},
        {
            "role": "assistant",
            "content": "Companies Act Section 139(6) के under Board appoint करती है.",
        },
    ]
    hi_q = "उसके बारे में Board vs members route बताओ"
    assert looks_like_followup(hi_q, hi_hist) is True
    assert "follow-up" in rewrite_followup_for_retrieval(hi_q, hi_hist)

    hinglish_hist = [
        {"role": "user", "content": "Explain GST ITC claim conditions."},
        {"role": "assistant", "content": "Invoice aur supplier compliance check karein."},
    ]
    hinglish_q = "Aur GSTR-2B reconcile kaise kare?"
    assert looks_like_followup(hinglish_q, hinglish_hist) is True
    rewritten = rewrite_followup_for_retrieval(hinglish_q, hinglish_hist)
    assert "GSTR-2B" in rewritten or "follow-up" in rewritten

    lang_switch = "Please answer in English with section references."
    assert looks_like_followup(lang_switch, hi_hist) is True


def test_unrelated_long_question_unchanged(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    q = "What is the capital of France and its population size today?"
    assert looks_like_followup(q, GST_HIST) is False
    assert rewrite_followup_for_retrieval(q, GST_HIST) == q


# --- P1-B history normalize / summarize --------------------------------------


def _long_history(n_pairs: int = 8) -> list[dict]:
    hist: list[dict] = []
    for i in range(n_pairs):
        hist.append(
            {
                "role": "user",
                "content": (
                    f"Turn {i}: discuss GST Section {16 + i} invoice matching "
                    f"and supplier compliance checklist item {i} " + ("details " * 20)
                ),
            }
        )
        hist.append(
            {
                "role": "assistant",
                "content": (
                    f"Answer {i}: Section {16 + i} requires documents and "
                    f"open question on Rule {30 + i}. " + ("context " * 20)
                ),
            }
        )
    return hist


def test_long_history_summarization_preserves_recent(monkeypatch):
    monkeypatch.setattr(settings, "HISTORY_SUMMARY_ENABLED", True)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(settings, "TOKEN_BUDGET_HISTORY", 350)
    monkeypatch.setattr(settings, "MAX_HISTORY_TURNS", 8)

    hist = _long_history(8)
    assert estimate_tokens("\n".join(m["content"] for m in hist)) > 350

    with patch("app.chat.memory.get_openai_client") as client_factory:
        client_factory.side_effect = AssertionError("no live OpenAI")
        out = summarize_history_if_needed(hist)

    assert out, "expected compacted history"
    # Recent turns retained (last user/assistant content markers).
    blob = "\n".join(m["content"] for m in out)
    assert "Turn 7:" in blob or "Answer 7:" in blob
    assert any(
        (m.get("content") or "").startswith("[Prior context summary]") for m in out
    )
    # Final budget still enforced.
    assert estimate_tokens(blob) <= settings.TOKEN_BUDGET_HISTORY + 5


def test_summarize_disabled_still_enforces_budget(monkeypatch):
    monkeypatch.setattr(settings, "HISTORY_SUMMARY_ENABLED", False)
    monkeypatch.setattr(settings, "TOKEN_BUDGET_HISTORY", 120)
    monkeypatch.setattr(settings, "MAX_HISTORY_TURNS", 8)
    hist = _long_history(6)
    out = summarize_history_if_needed(hist)
    assert not any(
        (m.get("content") or "").startswith("[Prior context summary]") for m in out
    )
    assert estimate_tokens("\n".join(m["content"] for m in out)) <= 125
    # Equivalent to normalize-only path.
    assert out == normalize_history(hist)


def test_does_not_repeatedly_resummarize_existing_summary(monkeypatch):
    monkeypatch.setattr(settings, "HISTORY_SUMMARY_ENABLED", True)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(settings, "TOKEN_BUDGET_HISTORY", 80)
    monkeypatch.setattr(settings, "MAX_HISTORY_TURNS", 8)

    prior = {
        "role": "assistant",
        "content": "[Prior context summary] GST Section 16 ITC open questions",
    }
    recent = [
        {"role": "user", "content": "q1 " + ("alpha " * 30)},
        {"role": "assistant", "content": "a1 " + ("beta " * 30)},
        {"role": "user", "content": "q2 " + ("gamma " * 30)},
        {"role": "assistant", "content": "a2 " + ("delta " * 30)},
    ]
    hist = [prior] + recent
    out = summarize_history_if_needed(hist)
    summaries = [
        m for m in out if (m.get("content") or "").startswith("[Prior context summary]")
    ]
    # Should reuse/keep a single summary prefix rather than nesting endlessly.
    assert len(summaries) <= 1
    if summaries:
        assert summaries[0]["content"].count("[Prior context summary]") == 1


def test_token_budget_enforcement_normalize(monkeypatch):
    monkeypatch.setattr(settings, "TOKEN_BUDGET_HISTORY", 50)
    monkeypatch.setattr(settings, "MAX_HISTORY_TURNS", 20)
    hist = _long_history(5)
    out = normalize_history(hist)
    assert estimate_tokens("\n".join(m["content"] for m in out)) <= 55
    assert len(out) < len(hist)


# --- P1-C idempotent persistence ---------------------------------------------


def _owner_session(user_id: int = 7) -> MagicMock:
    session = MagicMock()
    conv = MagicMock()
    conv.user_id = user_id
    session.get.return_value = conv
    return session


def test_repeated_request_same_client_turn_id_skips_duplicate(monkeypatch):
    monkeypatch.setattr(settings, "CONVERSATION_PERSIST_ENABLED", True)
    session = _owner_session(7)
    cid = uuid.uuid4()
    turn = "turn-abc-1"

    assert (
        persist_turn(
            session,
            conversation_id=cid,
            role="user",
            content="What is GST ITC?",
            user_id=7,
            client_turn_id=turn,
        )
        is True
    )
    assert session.add.call_count == 1

    assert (
        persist_turn(
            session,
            conversation_id=cid,
            role="user",
            content="What is GST ITC?",
            user_id=7,
            client_turn_id=turn,
        )
        is False
    )
    assert session.add.call_count == 1


def test_identical_questions_different_turn_ids_both_persist(monkeypatch):
    monkeypatch.setattr(settings, "CONVERSATION_PERSIST_ENABLED", True)
    session = _owner_session(7)
    cid = uuid.uuid4()
    text = "What is GST ITC?"

    assert (
        persist_turn(
            session,
            conversation_id=cid,
            role="user",
            content=text,
            user_id=7,
            client_turn_id="req-1",
        )
        is True
    )
    assert (
        persist_turn(
            session,
            conversation_id=cid,
            role="user",
            content=text,
            user_id=7,
            client_turn_id="req-2",
        )
        is True
    )
    assert session.add.call_count == 2


def test_unauthorized_persist_still_blocked_with_turn_id(monkeypatch):
    monkeypatch.setattr(settings, "CONVERSATION_PERSIST_ENABLED", True)
    session = _owner_session(1)  # owned by user 1
    with pytest.raises(HTTPException) as exc:
        persist_turn(
            session,
            conversation_id=uuid.uuid4(),
            role="user",
            content="attacker",
            user_id=2,
            client_turn_id="evil-turn",
        )
    assert exc.value.status_code == 403
    session.add.assert_not_called()
